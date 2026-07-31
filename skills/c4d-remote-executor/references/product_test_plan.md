# C4D Remote Executor 产品测试方案

## 目标与范围

验证当前 Bridge、Client、Skill 指令和当前 Cinema 4D 2024.5.1 环境可稳定完成常见操作，并确保修改请求在用户代码执行前获得可恢复备份。本个人 Skill 不验证旧 Bridge 协议、旧配置、旧 C4D 版本或历史兼容路径。

## 测试原则

- 先测试并冻结失败证据，再进入修复；不得边改边测。
- 所有场景改动、保存文件和恢复演练在临时文档及系统临时目录中完成。
- 测试开始和结束都采集原活动工程指纹；不把 Undo 当作原工程隔离手段。
- 任何 case 失败、client 非零退出、`ok != true`、非主线程执行、插件 hash 不一致或原工程状态变化，都阻断分享。
- Timeout、socket reset 和空响应属于未知完成状态；先读取 C4D 状态与生命周期日志，不盲目重发修改请求。
- JSON 报告、预览、备份和临时 C4D 文件不得提交仓库。

## 前置条件

1. 当前仓库工作区的既有变更来源明确。
2. Cinema 4D 已打开测试工程，完整 `remote_executor` 插件已加载并监听 `127.0.0.1:4567`。
3. 安装插件目录中的 `remote_executor.pyp`、`verification_core.py`、`preview_core.py`、`protection_core.py` 与仓库 source hash 一致。
4. 本机 Python 3 可运行；预览验证环境安装 Pillow。

## 执行顺序

```powershell
py -3 -X utf8 skills\c4d-remote-executor\tests\test_send_to_c4d.py -v
py -3 -X utf8 skills\c4d-remote-executor\tests\run_product_suite.py --quick
py -3 -X utf8 skills\c4d-remote-executor\tests\run_product_suite.py
```

快速套件使用 20 次串行和 20 次并发请求；完整套件使用 100 次串行和 160 次并发请求。每次运行在 `%TEMP%\C4DRemoteExecutorTests` 写入独立 JSON 报告。

## 产品用例矩阵

| ID | 覆盖范围 | 核心验收 |
|---|---|---|
| ENV-001 | C4D/Bridge 环境 | 版本、Python、活动文档、插件目录和主线程诊断可读 |
| OFF-001 | 离线语法 | Skill 内全部 `.py`/`.pyp` 可编译 |
| DST-001 | 部署一致性 | 四个插件运行文件 SHA-256 与仓库一致 |
| PRO-001 | 协议 | 非法 JSON、Unicode、命名空间隔离、4 MiB 上限和并发串行化符合契约 |
| C4D-001 | 常见操作 | Primitive、层级、PSR、材质/TextureTag、Bitmap 路径、Layer、可见性、Spline、Camera、Light、动画、Undo、保存/加载均通过 |
| VER-001 | 闭环验证 | before/after snapshot、diff 和 assertions 正确报告创建与修改 |
| VIS-001 | 视觉验证 | Viewport 预览可生成，尺寸、文件、像素方差和透明度检查有效 |
| MOG-001 | MoGraph | Cloner-to-PSR 三帧采样的实例数、轨道、键数和矩阵误差符合预期 |
| PERF-001 | 性能 | 10/100/1000/5000 对象 snapshot 均完成并记录耗时与 JSON 大小 |
| SAFE-001 | 自动保护 | 未保存 dirty、已保存 clean、已保存 dirty、中文文件名、外部恢复、manifest/hash、operation 复用、只读跳过、失败阻断全部通过 |
| TIME-001 | 超时 | 客户端能报告未知完成状态，Bridge 后续请求仍可恢复 |
| SOAK-001 | 稳定性 | 快速或完整串行/并发负载全部返回有效 JSON 和 `ok: true` |
| STATE-001 | 原工程保护 | 测试前后 changed、对象数、材质数和结构化场景 hash 完全一致 |

## SAFE-001 专项门槛

- 备份必须在用户代码前创建；备份失败时测试对象不得出现。
- 备份必须存在、非空、能由 C4D 重新载入，并与源文档对象/材质数量一致。
- Manifest 必须记录源文档 dirty 状态、`operation_id`、SHA-256、文件大小和验证结果。
- 同一文档和同一 `operation_id` 必须复用同一路径；不同 operation 必须产生独立备份。
- `--read-only` 不得生成备份；`--no-protect` 必须产生明确 warning。
- 保护过程不得改变活动文档、文档名/路径、dirty、时间、选择或活动 Camera。

## 发布判定

只有下列条件全部满足才可分享：

1. 离线测试全部通过。
2. 最终代码至少连续通过一次 quick 和一次 full；高风险保护逻辑改动应再重复一次 quick。
3. 三次运行均无 C4D crash、hang、timeout、socket reset 或未解释空响应。
4. 原测试工程在最终 `STATE-001` 中完全不变。
5. 最终 diff 只包含本任务所需代码、测试和文档，不包含报告、备份、场景或本机配置。

失败时保留报告路径和最小错误证据，完成测试阶段汇总后再修复。修复应先跑最窄验证，再按 quick、full 顺序回归。
