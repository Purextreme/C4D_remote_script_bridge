# C4D Bridge v2 主线程调度架构

## 目标与边界

Bridge v2 将网络 I/O 与 Cinema 4D 场景操作完全分层。Socket worker 只接收、解析、排队和返回 JSON；所有 Document、Object、BaseDraw、Camera、Viewport、Selection、Layer、Visibility、`DrawViews()`、`EventAdd()` 操作统一在 Cinema 4D 主线程执行。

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
    Main --> Execute["Snapshot / exec script / preview / assertions"]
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
    Queued --> Executing: CoreMessage on main thread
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
| DocumentCaptureContext | 创建/插入/激活 temp document；可选 clone；capture；`finally` 恢复并销毁 | 离开主线程运行 |

## 调度规则

1. 每个请求生成或沿用 `request_id`。
2. worker 将 Job 推入 FIFO，并用 `SpecialEventAdd()` 唤醒主线程。
3. 每次 `CoreMessage()` 只弹出并执行一个 Job；队列仍有任务时再次投递事件。
4. 执行前调用 `c4d.threading.GeIsMainThread()`；不是主线程则立即失败，不执行用户代码。
5. worker 等待 Job 的 `threading.Event`，超时返回结构化错误。已经开始的 C4D Python 调用无法被 Python API 安全抢占，因此超时只终止等待，不强杀主线程。
6. 停止 Bridge 时拒绝新请求、唤醒并失败所有排队 Job，再关闭 socket server。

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

新进程依次执行 A（仅 Document 生命周期）、B（Clone 生命周期）、C（Perspective）、D（四视图）。每项必须 10/10；任一 Bridge Timeout、Socket Reset 或 C4D `Responding=false` 立即停止。A-D 全部通过后才执行 E 的单 Document 复用对照；只有 Bridge 硬门槛全部通过后才允许恢复 Round 3 MiMo。
