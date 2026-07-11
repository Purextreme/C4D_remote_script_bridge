import importlib.util
import json
import os
import tempfile

path = r"D:\YANQ\C4D_remote_script_bridge\skills\c4d-remote-executor\assets\c4d_plugin\preview_core.py"
spec = importlib.util.spec_from_file_location("c4d_remote_preview_core", path)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)
output = os.path.join(tempfile.gettempdir(), "c4d_bridge_preview_core.png")
print(json.dumps({"ok": True, "test": "preview_core", "result": preview.render_preview(output)}, sort_keys=True))
