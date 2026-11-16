# 隔离预览沿用保存设置时可能阻塞桥接

- Status: absorbed
- Observed: 2026-11-11
- Cinema 4D: 2024.5.1
- Area: bridge

## Context

通过桥接在克隆文档中渲染预览，检查相机变换。

## Failed approach

调用 `RenderDocument` 时沿用了克隆文档的 `RenderData`，其中 `RDATA_SAVEIMAGE` 和 `RDATA_MULTIPASS_SAVEIMAGE` 均开启。Cinema 4D 显示 `Unable to write file...`，弹窗阻塞了主线程上的桥接执行，直到关闭弹窗后才返回 `RENDERRESULT_SAVINGFAILED`（`5`）。

## Working approach

关闭已确认的写入失败提示，查看桥接生命周期日志核实原请求已退出，再发送一次只读请求确认恢复。只需验证相机运镜和关键帧时，可在隔离文档内采样时间，直接比对相机矩阵和动画曲线。

## Evidence

渲染请求在执行约 300 秒后超时，客户端报告 `[WinError 10054]`。关闭弹窗后，渲染返回 `5`，排队的只读查询返回 `ok: true`。改用 `test_positive_camera.py` 的矩阵和关键帧检查后，位姿、曲线一致性断言通过，`ok` 和 `diagnostics.is_main_thread` 均为 `true`。

## Scope

已验证 Cinema 4D 2024.5.1 的弹窗表现和恢复步骤。具体写入失败的路径以及禁用输出后的渲染行为待验证。

## 复核

在独立的 2024.5.1 实例中，以文件作为输出目录的父路径时，原版 Viewport 弹出同样的错误并超过请求时限。关闭预览副本的三项保存开关后，同一复现场景在 Viewport 和 Standard 下只写出所需 PNG，原工程与测试场景的渲染设置一致。通用步骤已收入 SDK 的 file_io.md，并加入 VIS-001 回归。
