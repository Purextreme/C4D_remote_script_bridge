# C4D Bridge 闭环验证可行性报告

测试日期：2026-07-11
实测环境：Cinema 4D 2024.5.1 (`2024501`)，C4D Python 3.11.4，Windows；发送端 Python 3.10（本机未安装项目文档指定的 3.12）。
测试范围：向正式 bridge 增加向后兼容的 JSON 协议，并通过活动文档 probes 和 socket 端到端测试验证。测试产生的临时对象已清理。

## 结论

建议吸收的第一版架构是：**统一执行反馈 + shallow/detailed snapshot/diff + assertions + 按需 viewport preview**。

结构化验证是当前最成熟、成本最低的路径。实测 Scene Tree/Object Detail 核心字段、稳定 snapshot hash、完整 diff、逐条 assertion 均可工作。视觉链路已使用 BBox framing、临时 Camera、克隆 RenderData 和 client 图像有效性检测完成闭环。

bridge 现已统一使用 JSON，支持 request_id、duration、stdout/stderr、traceback、result、diff、assertions 和 preview。`doc.DoUndo()` 在当前 worker thread 中返回 `false`，不能把 Undo 当成可靠自动 rollback。传输层已有读取超时和请求大小限制，但脚本执行取消与 health 状态仍未纳入本轮。

## 可行性表

| 功能 | 状态 | C4D 2024.5.1 是否可用 | 稳定性 | 耗时 | 副作用 | 建议 |
|---|---|---:|---:|---:|---|---|
| Scene Tree | PASS | 是 | 高 | 结构化整组约 2.9 ms | 无（只读） | 第一版吸收；ID 不使用名称 |
| Object Detail | PASS | 是 | 高 | 同上 | 无（只读） | 吸收核心字段；字段读取异常会使 verification 失败 |
| Scene Snapshot | PASS | 是 | 高 | 同上 | 无（只读） | 默认 shallow，可选 detailed；排序后 hash |
| Scene Diff | PASS | 是 | 高 | 小场景约 0.8–1.3 ms | 无 | created/deleted/rename/reparent/transform/visibility/tag/material assignment 已验证 |
| Scene Assert | PASS | 是 | 高 | 同上 | 无（只读） | 第一版吸收；逐条隔离异常并返回 expected/actual |
| RenderDocument Preview | PASS | 是 | 高 | 640×360 约 63–195 ms | 临时 Camera，状态已恢复 | 已吸收为按需 `--preview`，默认 Viewport Renderer |
| GetDocPreviewBitmap | NOT_SUPPORTED | 未实测 | 未知 | 未测 | 未知 | 暂不吸收，优先级低 |
| CallCommand Frame All | NOT_SUPPORTED | 未实测 | 未知 | 未测 | 可能改变 viewport | 当前 bridge 是 worker thread，不建议作为核心路径 |
| CallCommand Frame Selected | NOT_SUPPORTED | 未实测 | 未知 | 未测 | 可能改变 selection/viewport | 同上 |
| BBox Camera Framing | PASS | 是 | 高 | 包含在 preview 耗时 | 临时 Camera 已清理 | C4D Camera 本地 +Z 指向目标 |
| Multi-view Preview | NOT_SUPPORTED | 未实现 | 未知 | 未测 | 未知 | 单视图稳定后再做 |
| UI Screenshot | NOT_SUPPORTED | 未实测 | 预期低 | 未测 | 依赖 UI | 不纳入核心方案 |
| Image Inspection | PASS | 是（client 侧） | 高 | 远低于渲染耗时 | 无 | 有效图和全黑图正负样本均通过 |
| Undo Rollback | UNSTABLE | `DoUndo()` 返回 false | 低 | 0.33 ms | 失败时残留对象（已清理） | 不作为事务保证；采用显式补偿或主线程调度后重测 |

## 关键实测证据

- 错误反馈：故意 `NameError` 后，JSON 响应包含 `PROBE_STDOUT`、`PROBE_STDERR` 和完整 traceback，并以 `ok: false` 返回。
- Object Tree：正确返回 Null → Cube 父子关系；重名歧义可由 GUID 规避。
- Identity：`GetGUID()` 存在，clone 的 GUID 与原对象不同。跨保存/重开、Undo/Redo 的稳定性尚未验证。
- Snapshot：同一临时场景连续 snapshot 的 SHA-256 相同，selection-only 变化不进入 hash 或 diff。
- Diff：创建 `Verify_Cube` 被识别为 `created`，包含 position、parent、tag 等细节。
- Assert：存在、父级、位置规则通过；不支持的规则仅该条失败，没有阻断其他规则。
- Feature detection：`c4d.documents.FrameScene` 不存在；`RENDERFLAGS_EXTERNAL` 和 `RENDERFLAGS_PREVIEWRENDER` 存在。
- Preview：错误相机方向曾生成黑图并被图像检查拒绝；修正后有效图片通过检查。因此“API 返回成功”不会被直接当作“视觉验证成功”。
- BBox preview 修正 Camera 的 +Z 朝向后成功生成有效图片；640×360 图片亮度均值 0.090088、方差 0.041993、alpha coverage 1.0。
- 完整 JSON socket 闭环（执行、diff、assert、preview、image inspection）约 203 ms，renderer、分辨率、输出路径、frame 和 scene camera 均恢复。
- 复杂场景闭环：Null 层级、Cube/Sphere/Cylinder、Plane、Light、Material 和 tags 共 6 个对象；创建 + assertions + 640×360 preview 约 339 ms。随后 rename/reparent/transform/render visibility diff 全部通过。
- 负样本：错误 reparent 与故意不存在对象均产生 `execution_ok: true`、`verification_ok: false`、`ok: false` 和 client 退出码 1；修正 probe 后通过。
- selection-only 变化保持 scene hash 不变且 diff 为空；preview 前后的 selection、camera、renderer、resolution、output path 和 frame 全部恢复。
- 最终传输层回归：非法 JSON 返回结构化 `ProtocolError`；每次执行使用 fresh namespace；两个并发请求被 execution lock 串行化，stdout 无交叉污染。
- 可移植性回归：项目内无用户目录、盘符、C4D profile ID 等绝对路径；probes 通过 `C4D_PATH_PREFS` 动态定位已安装插件。
- Shallow snapshot 性能：10/100/1000/5000 对象约 0.35/3.1/28/133 ms；JSON 约 3 KB/29 KB/289 KB/1.45 MB。
- Rollback：活动空文档中创建一个测试 Cube 后，`doc.DoUndo()` 返回 `false` 且对象仍存在；清理 probe 已删除该对象。

## 建议吸收顺序

1. 已统一 bridge JSON 响应 envelope：`request_id`、`ok`、`execution_ok`、`verification_ok`、`duration_ms`、`stdout`、`stderr`、`traceback`、`result`、`warnings`。
2. 已吸收只读的 Scene Tree、Object Detail、Snapshot、Diff 和 Assert。默认排除 selection、viewport 等易产生 hash 噪声的 UI 状态；大场景优先 shallow snapshot，按需启用 detailed。
3. 不承诺通用 Python “返回值”。`exec` 没有自然返回值，脚本通过保留变量 `_result` 返回结构化任务数据。
4. rollback 第一版采用显式 cleanup/compensation；若要真正事务化，应先把 C4D API 执行调度到主线程，再重新验证 Undo/Redo。
5. preview 已使用克隆 RenderData 和 BBox camera framing，默认使用 Viewport Renderer；只有用户明确要求验证正式渲染时才选择 Standard Renderer。PNG 必须先通过亮度方差、黑白/透明比例、尺寸、hash 检测，失败时 client 返回非零退出码。

## 尚未完成、不能宣称已验证的项目

- 关键帧/User Data、generator/deform cache 的语义级 diff。
- GUID 跨保存重开与 Undo/Redo 稳定性。
- Redshift/Octane 材质和 renderer。
- Render Queue、正式 RenderData 的完整前后状态 diff。
- 四视图、contact sheet、自动视觉修正闭环。

这些项目适合下一轮继续作为独立 probes，不应阻塞先吸收结构化 P0 能力。
