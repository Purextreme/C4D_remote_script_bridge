# C4D 插件设置和版本核对

已能正常调用且版本明确时跳过此页。客户端命令均从技能根目录运行。优先使用项目虚拟环境的 Python 3。

## 安装或连接异常

1. 确认目标 Cinema 4D 实例和版本。通过 `Edit > Preferences > Open Preferences Folder` 定位该版本的 `plugins` 目录。仅在安装或更新范围内操作，保留已有本地内容，避免覆盖未核对的改动。
2. 整体复制 [remote_executor](../assets/remote_executor/) 文件夹。插件目录应直接包含 `remote_executor.pyp`、`protection_core.py`、`verification_core.py`、`preview_core.py`。检查是否多套了一层目录或缺文件。无需手动拼装。
3. 确认当前工作已妥善保存并获准重启后，重新加载目标版本。控制台应输出 `C4D Remote Executor v2 listening on 127.0.0.1:4567`。只使用本机回环地址，不开放网络访问。
4. 连接失败先核对进程、控制台、端口对应实例和插件加载错误。多个实例时，先通过只读检查核对文档名和路径。目标不明确时停止写入并向用户确认。

## 只读版本探针

```powershell
python scripts\send_to_c4d.py --read-only --no-snapshot scripts\c4d\probe_c4d_version.py
```

检查退出码、`ok` 与 `diagnostics.is_main_thread`。此脚本用 `print`，解析外层 JSON 后再解析 `stdout` 中的 JSON，查看 `c4d_version_raw`、`c4d_version`、`version_type` 和 `sdk_docs_hint`。版本简写只含部分信息，不能据此断言补丁版本或当前工程身份。`sdk_docs_hint` 是查官方资料时的起点，未必精确匹配已安装版本。

如需核对工程，另存以下只读片段为工作区内的 UTF-8 文件，用同样的只读选项发送。核对响应的 `result`，路径为空时不能据此认定目标唯一。

```python
import c4d

doc = c4d.documents.GetActiveDocument()
if doc is None:
    raise RuntimeError("No active document")
_result = {"name": doc.GetDocumentName(), "path": doc.GetDocumentPath()}
```
