import importlib.util
import json
import os
import tempfile

import c4d

path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                    "plugins", "remote_executor", "preview_core.py")
spec = importlib.util.spec_from_file_location("c4d_remote_preview_core", path)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)
output = os.path.join(tempfile.gettempdir(), "c4d_bridge_preview_core.png")
print(json.dumps({"ok": True, "test": "preview_core", "result": preview.render_preview(output)}, sort_keys=True))
