# C4D 结果、断言和画面验收

从技能根目录运行。先读标准输出中的外层 JSON。若请求失败，区分脚本已执行、验收失败和完成情况未知，再决定如何恢复。

## 最小证据

| 目标 | 检查位置 |
|---|---|
| 执行与保护 | 退出码、`ok`、`execution_ok`、`verification_ok`、`error`、`verification_error`、`warnings`、`diagnostics.is_main_thread`。有保护的写操作核对 `protection.ok`、`operation_id`、`reused` 和 `protection.backup` 里的 `validated`、`path`、`sha256`、`manifest_path`。 |
| 自定义结果 | `_result` 写入响应的 `result`，脚本 `print` 进入 `stdout`。只输出成功标记不能证明对象状态。 |
| 对象与层级 | 比对 `verification.before` 和 `verification.after` 的 `objects`，核对 ID、名称、父子关系和变换，再查 `verification.diff` 的 `created`、`deleted`、`modified`。 |
| 选中状态 | `scene_hash` 和 `diff` 都忽略 `selected`。直接检查快照对象的 `selected` 或脚本回读的目标列表。禁止把会改变选择的脚本标为只读。 |
| 矩阵、材质与动画 | `--detailed` 增加矩阵、标签、包围盒和轨道数等。PSR 字段为相对变换，世界空间要看 `global_matrix`。逐轨键数、采样值和未覆盖属性用专项脚本回读。 |

## 结构化断言

用唯一对象名。下例假设场景中已有 `Product`，父对象是 `Root`。换成实际目标后把内容存为 UTF-8 JSON 文件，配合只读检查脚本发送。

```json
{
  "rules": [
    {"type": "object_exists", "object": "Product"},
    {"type": "parent_is", "object": "Product", "expected": "Root"}
  ]
}
```

```powershell
python scripts\send_to_c4d.py --read-only --assertions "C:\work\rules.json" "C:\work\inspect.py"
```

检查 `verification.assertions.passed` 和各条实际值。重名会导致歧义，应换成按身份和层级核验的脚本。`tag_exists` 和 `material_assigned` 自动要求详细快照。断言会触发快照，不能依赖 `--no-snapshot` 省略它。可用规则见[验证模块](../assets/remote_executor/verification_core.py)。

## 视觉证据

仅在需要时使用 `--preview`。它会临时布置相机和渲染并写预览文件，不与 `--read-only` 混用。先确认客户端可用 Pillow，结构化检查不依赖 Pillow。单独补预览时使用只做检查的脚本承载，保留保护并复用当前操作 ID，避免重放原修改。

```powershell
python scripts\send_to_c4d.py --operation-id $op --preview "C:\work\inspect.py"
```

默认视口预览 1024 × 1024，正交活动视图保留原方向。明确要求 Standard 渲染时才加 `--preview-renderer standard`。此接口仅支持 `viewport` 和 `standard`，无法代表其他渲染器的最终外观。

核对 `verification.preview.path`、`renderer` 以及 `inspection.valid` 并查看图片。全透明、接近纯黑或纯白、低方差会触发验收失败。若缺少预览、断言不通过或客户端图像检查失败，检查 `warnings` 和现场。`execution_ok: true` 时修改可能已完成，先只读核对。

多层或多部件 EXR 的 Octane Beauty、Cryptomatte 等指定通道用 OpenImageIO。可参考本机的 [EXR 工具说明](../../task-cards/references/multilayer-exr-openimageio.md)。
