# C4D Bridge v2 主线程调度架构

## 目标与边界

Bridge v2 将网络 I/O 与 Cinema 4D 场景操作完全分层。Socket worker 只接收、解析、排队和返回 JSON；执行前保护、用户脚本以及所有 Document、Object、BaseDraw、Camera、Viewport、Selection、Layer、Visibility、`DrawViews()`、`EventAdd()` 操作统一在 Cinema 4D 主线程执行。

`c4d.SpecialEventAdd()` 是唯一允许从 worker 路径触发的 C4D 调用，因为 Maxon 官方将它定义为从其他线程向主线程内部消息队列投递自定义事件的入口。它不读取或修改 Scene。

## 架构图

```mermaid
flowchart LR
    Client["Codex Client"] -->|"TCP / JSON request"| Socket["Socket Worker Thread"]
    Socket -->|"validate transport + JSON"| Queue["Thread-safe FIFO Queue"]
    Queue -->|"enqueue Job(request_id, Event, timeout)"| Notify["SpecialEventAdd(dispatcher_plugin_id)"]
    Notify -->|"CoreMessage"| Dispatcher["MainThreadDispatcher"]
    Dispatcher --> Guard{"GeIsMainThread()?"}
    Guard -->|"false"| Reject["Fail immediately + diagnostics"]
    Guard -->|"true"| Main["C4D Main Thread"]
    Main --> Intent{"request intent"}
    Intent -->|"read_only"| Execute["Snapshot / exec script / preview / assertions"]
    Intent -->|"mutate"| Protect["Save backup + reopen validation + manifest"]
    Protect -->|"failed"| RejectProtection["ProtectionError; do not run user code"]
    Protect -->|"created or reused"| Execute
    Execute --> Context["DocumentCaptureContext"]
    Context --> Temp["Temporary Document"]
    Temp --> Restore["finally: restore active doc + kill temp doc"]
    Restore --> Result["Result + exception + timing diagnostics"]
    Result --> Signal["Signal worker Event"]
    Signal --> Socket
    Socket -->|"TCP / JSON response"| Client
```

## 请求状态机

```mermaid
stateDiagram-v2
    [*] --> Received
    Received --> Queued
    Queued --> Protecting: mutate request on main thread
    Queued --> Executing: read-only request on main thread
    Protecting --> Executing: backup created or reused
    Protecting --> Failed: protection error
    Queued --> TimedOut: queue wait exceeds timeout
    Executing --> Completed
    Executing --> Failed: exception captured
    Completed --> Returned
    Failed --> Returned
    TimedOut --> Returned
    Returned --> [*]
```

## 线程职责

| 组件 | 允许 | 禁止 |
|---|---|---|
| Socket worker | socket、JSON、queue、threading、logging、time；调用 dispatcher 的 enqueue/wait | Scene、Document、Object、BaseDraw、Camera、Viewport、Selection、Layer、Visibility、`DrawViews()`、`EventAdd()` |
| MainThreadDispatcher | FIFO 取出单个 Job；主线程校验；执行；捕获异常；写入结果；唤醒 worker | 网络读写 |
| Protection Core | 主线程创建 AUTOSAVE 备份、恢复性重开、摘要校验、hash、manifest、operation cache | worker 线程运行；备份失败后继续执行用户代码 |
| DocumentCaptureContext | 创建/插入/激活 temp document；可选 clone；capture；`finally` 恢复并销毁 | 离开主线程运行 |

## 调度规则

1. 每个请求生成或沿用 `request_id`。
2. worker 将 Job 推入 FIFO，并用 `SpecialEventAdd()` 唤醒主线程。
3. 每次 `CoreMessage()` 只弹出并执行一个 Job；队列仍有任务时再次投递事件。
4. 执行前调用 `c4d.threading.GeIsMainThread()`；不是主线程则立即失败，不执行用户代码。
5. worker 等待 Job 的 `threading.Event`，超时返回结构化错误。已经开始的 C4D Python 调用无法被 Python API 安全抢占，因此超时只终止等待，不强杀主线程。
6. 停止 Bridge 时拒绝新请求、唤醒并失败所有排队 Job，再关闭 socket server。

## 自动保护契约

1. 缺少 `safety` 时按 `intent=mutate`、`protect=true` 处理。
2. 修改请求在 `exec()` 前备份活动文档；保存使用 `SAVEDOCUMENTFLAGS_AUTOSAVE | SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST`。
3. 备份后重新载入文件并比对对象、材质数量，同时校验活动文档、名称、路径、dirty、时间、选择和 Camera 未变化。
4. 最终文件采用唯一命名并附带 JSON manifest、SHA-256 和文件大小。临时 `.partial` 文件在失败时清理。
5. 同一 C4D 文档与同一 `operation_id` 在 24 小时内复用同一已验证备份；未保存文档使用 C4D 文档 `==` 语义识别，不能使用 Python `id()` 或 `is`。
6. 任一步失败返回 `ProtectionError`，不得执行用户代码。显式绕过保护必须返回 warning。

## 生命周期与可观测性

`BridgeLifecycle.log` 对每个 `request_id` 记录：

- Receive Request
- Queue Push / Queue Pop
- Begin Execute
- Create Temp Document / Insert Document / Set Active
- Capture
- Restore / Kill Document
- Return Result
- Timeout / Exception / Shutdown

每个响应包含：

```json
{
  "request_id": "...",
  "protection": {
    "ok": true,
    "intent": "mutate",
    "operation_id": "...",
    "reused": false,
    "backup": {"path": "...", "manifest_path": "...", "validated": true}
  },
  "diagnostics": {
    "worker_thread_id": 0,
    "dispatcher_thread_id": 0,
    "is_main_thread": true,
    "queue_wait_ms": 0.0,
    "execution_ms": 0.0,
    "total_ms": 0.0
  }
}
```

## 验证门槛

分享或部署 Skill 前必须依次通过离线 client 测试、`run_product_suite.py --quick` 和完整 `run_product_suite.py`。13 个产品用例必须全部通过，安装插件与仓库 hash 必须一致，`STATE-001` 必须证明原活动工程的 changed 状态、对象数、材质数和场景指纹完全不变。详细矩阵见 `product_test_plan.md`。
