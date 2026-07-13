# 分批将 Cloner 动画烘焙为独立对象 PSR 关键帧

## 状态

- **verified in C4D 2024.5.1**（`c4d.GetC4DVersion() == 2024501`）
- 验证日期：2026-07-13
- Bridge v2 迁移与实测日期：2026-07-13。
- Bridge v2 回归场景：临时文档、默认 Cloner、2 个实例、0–2 帧；每个对象 9 条 PSR 分量轨道，每条轨道 3 个关键帧。
- Bridge v2 回归结果：连续两次 `ok: true`，`diagnostics.is_main_thread: true`，最大矩阵误差为 `0.0`；活动文档测试前后 scene hash 与对象数一致。
- 验证场景：1 个 Cloner、16 个实例、0–172 帧、25 fps
- 结果：生成 16 个独立对象；每个对象有 9 条位置/缩放/旋转分量轨道；每条轨道有 173 个逐帧关键帧。
- 在第 0、86、172 帧比较 `baked.GetMg()` 与 `cloner.GetMg() * mo_matrix`，最大矩阵误差为 `1.3897068442546529e-14`，可视为一致。

## 关键结论

不要用单个 bridge 请求完成整段烘焙。Bridge v2 通过 `MainThreadDispatcher` 串行执行请求；一次采样 173 帧并写入约 24,912 个分量关键帧会持续占用 C4D 主线程。Worker 最多等待五分钟，但已经开始的 C4D Python 调用无法安全取消，因此超时不代表烘焙已经停止。

旧 bridge 的首次实测在约 29.5 秒后以 `WinError 10054` 断开。该结果只作为长任务风险的历史证据，不应视为 Bridge v2 的超时行为。

稳定方案是把工作拆成可恢复的小步骤：

1. 探测并锁定目标 Cloner，确认源子对象、帧范围及 `MoData` 实例数。
2. 单独创建结果 Null、独立源对象副本和 9 条空 PSR 分量轨道，不在这一步采样动画。
3. 每次 bridge 请求只处理 3 帧。每批从第一条轨道的最后关键帧时间推导下一帧，因此请求失败后可以继续。
4. 完成后恢复结果层级显示，选中结果，并用轨道/关键帧计数和多个时间点的矩阵比较做验证。

旧 bridge 实测 3 帧一批时，每次调用约 0.2–0.8 秒，C4D 保持可响应。Bridge v2 的小型临时文档回归两次分别耗时约 214 ms 和 191 ms；这只验证架构与正确性，不代表大型正式场景性能。实际烘焙仍应从 3 帧开始，并根据响应中的 `diagnostics.execution_ms` 保守调整。

## Bridge v2 执行约束

- Socket worker 只传输、解析和排队。Cloner 求值、`MoData` 读取、对象与轨道修改、验证和 `EventAdd()` 都必须留在由 `MainThreadDispatcher` 调度的脚本路径中。
- 每个 chunk 只有在响应满足 `ok: true`、`diagnostics.is_main_thread: true`，且没有 `BridgeTimeout` 时才算已确认完成。
- 收到 `BridgeTimeout`、socket error 或空响应时，立即停止提交后续 chunk。超时任务可能仍在主线程执行；等待 C4D 恢复响应后，从 scene 中最后一个已写关键帧重新解析进度，不要盲目重试同一批。
- 不要依赖请求之间的 Python globals、worker thread ID 或 dispatcher thread ID。跨请求状态只存放在可验证的 scene 数据中。

## 每帧采样与写键

每个 chunk 必须重新从文档解析目标对象，不依赖 bridge 的 Python globals，也不要只依赖当前活动选择；本次验证过程中活动选择曾从 `Cloner` 变为 `Plain` 效应器。

```python
time = c4d.BaseTime(frame, fps)
doc.SetTime(time)
doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_0)

mo_data = c4d.modules.mograph.GeGetMoData(cloner)
matrices = mo_data.GetArray(c4d.MODATA_MATRIX)
global_matrix = cloner.GetMg() * matrices[index]

baked_object.SetMl(global_matrix)  # result root is identity
position = baked_object.GetRelPos()
scale = baked_object.GetRelScale()
rotation = baked_object.GetRelRot()
```

为位置、缩放和旋转分别建立 X/Y/Z 分量轨道：

```python
desc_id = c4d.DescID(
    c4d.DescLevel(c4d.ID_BASEOBJECT_REL_POSITION, c4d.DTYPE_VECTOR, 0),
    c4d.DescLevel(c4d.VECTOR_X, c4d.DTYPE_REAL, 0),
)
track = c4d.CTrack(node, desc_id)
node.InsertTrackSorted(track)
curve = track.GetCurve()
result = curve.AddKey(time)
key = result["key"]
key.SetValue(curve, position.x)
key.SetInterpolation(curve, c4d.CINTERPOLATION_LINEAR)
```

同样处理：

- `ID_BASEOBJECT_REL_POSITION`
- `ID_BASEOBJECT_REL_SCALE`
- `ID_BASEOBJECT_REL_ROTATION`
- `VECTOR_X` / `VECTOR_Y` / `VECTOR_Z`

## Chunk 安全规则

- 创建阶段与采样阶段分离；创建失败时不要留下命名相同的半成品。
- 每批开始时检查结果对象数量与 `len(MODATA_MATRIX)` 一致。实例数随时间变化时立即停止；仅靠 PSR 轨道无法安全表达实例的新增和删除。
- 每批对已有结果对象使用 `UNDOTYPE_CHANGE`，并用 `StartUndo()` / `EndUndo()` 包围。
- 每批结束时通过 `_result` 返回处理的首尾帧和下一帧，并核对响应中的 `diagnostics`；scene 中最后一个关键帧仍是断线或超时后的最终进度依据。
- 烘焙过程中可暂时把结果根层级设为 `MODE_OFF`，避免原 Cloner 与结果同时求值和显示；最后一批再恢复 `MODE_UNDEF`。
- 始终在 `finally` 中恢复原始文档时间；完成后调用 `ExecutePasses()` 和 `EventAdd()`。
- 原 Cloner 保持不变。不要自动删除或禁用原对象。

## 完成验证

可先运行不修改活动文档的 Bridge v2 小型回归：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\references\c4d_sdk_knowledge\verify_scripts\verify_bridge_v2_cloner_bake.py
```

至少检查：

1. 结果对象数等于固定的 Cloner 实例数。
2. 每个对象恰好有 9 条 PSR 分量轨道。
3. 每条轨道关键帧数等于包含首尾帧的采样帧数。
4. 在首帧、中间帧和末帧重新求值 Cloner，并比较：

```python
expected = cloner.GetMg() * mo_matrices[index]
actual = baked_objects[index].GetMg()
```

比较 `off`、`v1`、`v2`、`v3` 四个向量的最大长度差。只有误差处于浮点容差范围内，才能报告烘焙成功。

## 适用边界

此 recipe 适用于实例数量固定、可由 PSR 表达的 Cloner 动画。它不会表达拓扑变化、实例增删、源对象切换或仅存在于缓存中的可见性状态。遇到这些情况，应改用 Alembic/缓存工作流，或单独设计可见性与对象生命周期轨道。
