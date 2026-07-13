# 分批将 Cloner 动画烘焙为独立对象 PSR 关键帧

## 状态

- **verified in C4D 2024.5.1**（`c4d.GetC4DVersion() == 2024501`）
- 验证日期：2026-07-13
- 验证场景：1 个 Cloner、16 个实例、0–172 帧、25 fps
- 结果：生成 16 个独立对象；每个对象有 9 条位置/缩放/旋转分量轨道；每条轨道有 173 个逐帧关键帧。
- 在第 0、86、172 帧比较 `baked.GetMg()` 与 `cloner.GetMg() * mo_matrix`，最大矩阵误差为 `1.3897068442546529e-14`，可视为一致。

## 关键结论

不要用单个同步 bridge 请求完成整段烘焙。本次首次尝试在一次请求中采样 173 帧并准备写入约 24,912 个分量关键帧，C4D 主线程长时间被占用，约 29.5 秒后连接以 `WinError 10054` 关闭。

稳定方案是把工作拆成可恢复的小步骤：

1. 探测并锁定目标 Cloner，确认源子对象、帧范围及 `MoData` 实例数。
2. 单独创建结果 Null、独立源对象副本和 9 条空 PSR 分量轨道，不在这一步采样动画。
3. 每次 bridge 请求只处理 3 帧。每批从第一条轨道的最后关键帧时间推导下一帧，因此请求失败后可以继续。
4. 完成后恢复结果层级显示，选中结果，并用轨道/关键帧计数和多个时间点的矩阵比较做验证。

实测 3 帧一批时，每次调用约 0.2–0.8 秒，C4D 保持可响应。批量大小可以保守地从 3 开始，不要在未测量前大幅增加。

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
- 烘焙过程中可暂时把结果根层级设为 `MODE_OFF`，避免原 Cloner 与结果同时求值和显示；最后一批再恢复 `MODE_UNDEF`。
- 始终在 `finally` 中恢复原始文档时间；完成后调用 `ExecutePasses()` 和 `EventAdd()`。
- 原 Cloner 保持不变。不要自动删除或禁用原对象。

## 完成验证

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
