---
name: c4d-remote-executor
description: 通过本机 Python 桥接检查、创建、修改或验证运行中的 Cinema 4D（C4D）场景，也用于查随附的 C4D SDK 实测用法、编写场景脚本和分批烘焙 Cloner 动画。
---

# C4D Remote Executor

命令从技能根目录运行，优先用项目虚拟环境。仅查 API 或写脚本时无需连接。实机操作限定本机 Bridge v2 `127.0.0.1:4567`，先确认活动文档和目标。安装、连接或版本不确定时看[设置与版本探针](references/setup.md)。沿用当前协议和已验证版本，未经要求不加旧版兼容逻辑。

## 按任务取资料

- 写 C4D 脚本先查 [SDK 索引](references/c4d_sdk_knowledge/index.json)，按任务语义只读直接相关的 `api/` 或 `recipes/`。优先使用标明在 C4D 2024.5.1 验证过的条目。普通 PSR 变换无需加载烘焙指南。
- 只有接口存疑或标为待验证时查[未决问题](references/c4d_sdk_knowledge/pending_verify.md)。先在隔离环境做小探针，确认后才用于工作场景。本地材料和实测仍不足时查 [Maxon 官方 SDK](https://developers.maxon.net/docs/py/) 和官方示例，不猜 API。
- 需要现成示例时查[脚本用途与副作用](references/script-index.md)。长动画、批量写键或 Cloner 转 PSR 先看[分批与断点恢复](references/animation-baking.md)。

## 发送前分清读写

1. **纯读取**才能传 `--read-only`。脚本不得改变文档、选择、设置、渲染状态、文件或其他 C4D 状态。只有无需前后快照的只读探针才加 `--no-snapshot`。
2. **可能写入**保持默认 `intent=mutate`、`protect=true`。首次执行前桥接另存备份，重新载入并核对对象和材质数、原文档状态，生成 SHA-256 和 JSON 清单。`ProtectionError` 时停止，目标代码未执行。缺失安全设置默认受保护，格式错误应纠正后再发。
3. 同文档、同一逻辑修改的分批请求复用一个明确的 `--operation-id`，首次生成 `$op = [guid]::NewGuid().ToString()` 并记下值。跨进程传回原值，插件缓存有效时 24 小时内可复用备份，重复提交仍会执行。换文档或任务另起 ID。`--no-protect` 仅限隔离的临时文档测试或用户明确同意跳过备份，必须核对绕过警告。
4. 先按唯一身份和层级核实目标，尤其删除或重排时收窄范围。修改用 `StartUndo()`，按类型 `AddUndo`，修改、删除前登记，新建插入后登记。`finally` 中 `EndUndo()`，刷新用 `c4d.EventAdd()`。备份与 Undo 都要保留。

## 提交与验收

脚本放在任务工作区，保存为 UTF-8。每次在全新命名空间执行，`__name__ == "__c4d_remote_executor__"`，无 `__file__`，脚本目录不会自动加入 `sys.path`。在顶层调用 `main()`，用 `_result` 返回可序列化的数据。所有场景 API、验证与预览都经 `MainThreadDispatcher` 在主线程执行，socket 线程仅负责传输和排队。

只读回查场景用 `python scripts\send_to_c4d.py --read-only "C:\work\inspect.py"`。查看矩阵、标签或轨道数量时加 `--detailed`，从 `verification.after` 取快照。选择变化需直接核对 `selected`，场景哈希和差异都忽略它。需要跨文件加载工具时见[本地模块加载](references/script-index.md)。

写入示例使用上一步的 ID 和实际脚本路径。先查语法，失败即停。

```powershell
python -m py_compile "C:\work\edit.py"
if ($LASTEXITCODE -ne 0) { throw "Syntax check failed" }
python scripts\send_to_c4d.py --operation-id $op "C:\work\edit.py"
```

- 请求上限 4 MiB。等候上限 5 分钟，已开始的调用无法自动取消或回滚。`BridgeTimeout`、断线或空响应后停止提交。恢复响应后只读核对现场，确认完成范围再续做。
- 核对 `execution_ok`、`verification_ok`、`protection`、`diagnostics.is_main_thread`、`result`、`verification.diff`、断言及警告。只有退出码为 0 且 `ok: true` 才算调用成功。再按目标核对对象、层级、材质或关键帧。验证失败先查已生效的修改，不盲目重发。
- 需要[断言或视觉验收](references/verification.md)时优先用结构化断言。几何、构图、可见性或材质需要画面时才加预览，默认视口。用户明确要求才用标准渲染器。
- 普通成功不改技能。有新实证且可复用时，完成任务核验后按[记录规则](references/self_improvement.md)只留候选。日常不翻旧候选、不改 SDK 正文。正式吸收需另行明确批审并复现。发布前按[产品测试方案](references/product_test_plan.md)验收。
