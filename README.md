# C4D Remote Executor Skill

面向 Codex agent 的 Cinema 4D Python 本机桥接 skill。它把运行时 client、C4D 插件资产和 C4D Python SDK 速查表放在同一个 skill 目录中，方便复制到新机器使用。

## 文件结构

```text
skills/c4d-remote-executor/
  SKILL.md
  agents/openai.yaml
  scripts/send_to_c4d.py
  scripts/c4d/
  tests/                       # 离线测试与 C4D 产品回归套件
  assets/remote_executor/       # 可直接复制的完整 C4D 插件文件夹
  references/bridge_v2_architecture.md
  references/product_test_plan.md
  references/c4d_sdk_knowledge/
```

## 安装 Skill

在本仓库根目录运行：

```powershell
Copy-Item -Recurse -Force .\skills\c4d-remote-executor $env:USERPROFILE\.codex\skills\c4d-remote-executor
```

新 Codex 会话中可以直接使用：

```text
用 $c4d-remote-executor 在 C4D 里创建几个对象
```

## 安装 C4D 插件

1. 在 C4D 中打开 `Edit > Preferences > Open Preferences Folder`。
2. 进入 `plugins` 目录；如果 C4D 尚未生成该目录，再创建它。
3. 将仓库中的 `skills/c4d-remote-executor/assets/remote_executor/` 文件夹整体复制到 `plugins` 目录。
4. 重启 Cinema 4D。

复制完成后的结构应为：

```text
plugins/
  remote_executor/
    remote_executor.pyp
    preview_core.py
    protection_core.py
    verification_core.py
```

不要只复制其中的 `.pyp` 文件，也不需要手动创建 `remote_executor` 文件夹；仓库已经提供了完整目录。

启动成功后，C4D 控制台会输出：

```text
C4D Remote Executor v2 listening on 127.0.0.1:4567
```

插件只绑定 `127.0.0.1:4567`，用于限制为本机访问。

## Bridge v2 线程模型

Socket worker 只负责网络传输、JSON 解析、排队和返回结果。用户脚本、scene snapshot、assertions、preview，以及所有 Document、Object 和 Viewport 操作，均由 `MainThreadDispatcher` 调度到 Cinema 4D 主线程执行，避免从 socket worker 访问 C4D 场景 API 导致不稳定或卡死。

每个请求响应都包含 `diagnostics`，用于报告 worker、dispatcher、队列等待和主线程执行耗时。Worker 最多等待五分钟；若 C4D Python 调用已经开始，超时只能停止等待，不能安全地中断执行或自动回滚。完整设计见 `skills/c4d-remote-executor/references/bridge_v2_architecture.md`。

## 自动保护

Client 默认把请求视为会修改场景，并在执行用户代码前创建 C4D 备份。备份使用 `AUTOSAVE | DONTADDTORECENTLIST`，不会覆盖源文件、加入最近文件或改变当前文档的名称、路径、dirty 状态、时间、选择和活动 Camera。备份会被重新载入验证，并生成包含 SHA-256、文件大小、文档状态和 `operation_id` 的 JSON manifest；任一步失败都会阻止用户代码执行。

同一文档、同一 `operation_id` 在 24 小时内复用同一份已验证备份，适合分块动画或批量操作：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py --operation-id my-job-001 path\to\chunk.py
```

纯读取脚本应明确使用 `--read-only`，不需要场景快照时可同时使用 `--no-snapshot`：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py --read-only --no-snapshot path\to\probe.py
```

`--no-protect` 只用于明确隔离的临时测试；它会在响应中产生绕过保护警告。自动备份是灾难恢复保障，不能替代场景操作自身的 Undo 事务。

## 手动运行 Client

在本仓库根目录打开 PowerShell：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\scripts\c4d\test_create_cube.py
```

成功时终端会打印包含 `ok: true`、scene snapshot 和 diff 的 JSON；C4D 当前场景中会创建一个名称为 `Remote_Test_Cube` 的 Cube。

运行版本探针：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\scripts\c4d\probe_c4d_version.py
```

发送自定义脚本：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py path\to\your_script.py
```

脚本可给保留变量 `_result` 赋值，JSON 响应会返回该值。按需添加 scene assertions 和预览：

```powershell
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py --assertions rules.json --preview path\to\your_script.py
```

`--preview` 默认以 1024×1024 输出，并使用临时 Camera、Viewport Renderer 和克隆的 settings，不修改正式 RenderData；正交活动视图会保留 front、back、left、right、top 或 bottom 方向。client 会拒绝全黑、全白、全透明或低方差图片，并以非零退出码报告 assertion 或图像验证失败。只有用户明确要求验证标准渲染结果时，才使用 `--preview-renderer standard`。
图像检查按需依赖 `Pillow`（`py -3 -m pip install Pillow`）；不使用 `--preview` 时不需要该依赖。

## 产品测试

离线检查：

```powershell
py -3 -X utf8 skills\c4d-remote-executor\tests\test_send_to_c4d.py -v
```

C4D 快速回归与完整回归：

```powershell
py -3 -X utf8 skills\c4d-remote-executor\tests\run_product_suite.py --quick
py -3 -X utf8 skills\c4d-remote-executor\tests\run_product_suite.py
```

套件覆盖常见对象、层级、PSR、材质、Tag、Layer、可见性、样条、Camera、Light、动画、Undo、保存/加载、结构化验证、预览、MoGraph、超时、并发和自动保护。所有场景改动在临时文档内完成，最后对原活动工程做状态与场景指纹对比。JSON 报告写入系统临时目录，不进入仓库。严格测试流程和发布门槛见 `skills/c4d-remote-executor/references/product_test_plan.md`。

## 速查表使用原则

SDK 速查表位于 `skills/c4d-remote-executor/references/c4d_sdk_knowledge/`。

Agent 正常写 C4D 脚本时应先读 `index.json`，再按需读取最小相关的 `api/*.md` 或 `recipes/*.md`。只有遇到未验证 API 时才读 `pending_verify.md`，本地速查表和 C4D 实测都不足时再查官方 Maxon SDK。

## 当前状态

- Bridge v2 已将 C4D API 和用户脚本执行统一迁移到 Cinema 4D 主线程。
- 修改请求默认启用执行前自动备份；已验证未保存文档、已保存干净文档、已保存 dirty 文档、中文文件名、备份恢复、operation 复用和失败阻断。
- 已完成第一轮 C4D 2024.5.1 实测验证。
- Cloner-to-PSR 技能卡已完成 Bridge v2 临时文档回归：3 帧、9 条 PSR 分量轨道、主线程执行，活动文档保持不变。
- 已验证常用对象、材质、tag、选中对象、文档材质、layer、bitmap shader 路径替换等高频 API。
- 仍需谨慎对待 `StopAllThreads()` 在复杂建模器、动画刷新、大型文档操作中的必要性。
- 后续优化重点是继续补充小型 verified recipes，而不是扩大成完整 SDK 镜像。
