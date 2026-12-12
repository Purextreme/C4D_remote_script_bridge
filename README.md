# C4D Remote Executor

通过本机 Python 客户端对运行中的 Cinema 4D 发送任务，返回 JSON 结果、场景快照和差异。仓库包含完整的 Bridge v2 插件和按任务检索的 SDK 资料。[技能入口](SKILL.md)说明了日常操作与保护要求。

## 首次安装

目标目录尚不存在时，在 PowerShell 执行下列命令。已有安装在原目录更新，保留本机配置与未提交文件。

```powershell
git clone https://github.com/Purextreme/C4D_remote_script_bridge.git "$env:USERPROFILE\.codex\skills\c4d-remote-executor"
```

按[安装和版本核对](references/setup.md)将 `assets/remote_executor/` 整体复制到目标版本的 `plugins` 目录。确认 C4D 控制台显示 `C4D Remote Executor v2 listening on 127.0.0.1:4567`，保持本机回环监听。客户端命令均从仓库根目录运行。

## 先检查连接

```powershell
python scripts\send_to_c4d.py --read-only --no-snapshot scripts\c4d\probe_c4d_version.py
```

检查退出码、`ok` 和 `stdout` 的版本数据。这个探针无需备份和快照。修改前另核对活动文档。新 Codex 会话中可使用 `$c4d-remote-executor 检查当前场景的对象层级`。创建立方体、清理演示场景、删除选择等示例均会写入，先看[脚本用途与副作用](references/script-index.md)。

## 修改及核验

- 客户端默认按写操作处理。首次写入前另存备份，回读并核对对象和材质数、原文档状态，再写入含 SHA-256 的清单。保护失败不会执行目标代码。脚本仍需使用 Undo。
- 同一文档的同一分批任务固定一个 `--operation-id`。插件缓存有效时可在 24 小时内复用备份。该标识不阻止重复执行。受保护的写入示例见[入口](SKILL.md)。
- 仅明确不会改变文档、选择、设置、渲染或文件的脚本才能传 `--read-only`。需要快照时保留默认设置。`--no-protect` 仅限隔离测试或经用户明确同意的例外，并核实警告。
- Socket worker 处理传输与排队，主线程负责执行、验收和预览。等候超时无法取消已开始的脚本，先读取现场再续做。调用成功需要退出码 0 且 `ok: true`，交付还要核对任务目标。

## 按需查阅

| 任务 | 资料 |
|---|---|
| 编写场景脚本 | [SDK 关键词索引](references/c4d_sdk_knowledge/index.json)，只打开相关 API 和配方。实测基线为 C4D 2024.5.1。 |
| 判断层级、选择、材质、运动或画面 | [快照、断言和预览](references/verification.md) |
| Cloner 转 PSR 或大量写键 | [分批烘焙与恢复](references/animation-baking.md) |
| 记录新行为或复核候选 | [记录与批量审核](references/self_improvement.md)，普通成功不改 SDK。 |
| 维护插件和发布 | [线程架构](references/bridge_v2_architecture.md)和[产品测试方案](references/product_test_plan.md)。发布前必须完成离线、快速和完整回归，含 `STATE-001`。 |
