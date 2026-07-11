import json
import os

import c4d

plugin_path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                           "plugins", "remote_executor", "remote_executor.pyp")
namespace = {"__file__": plugin_path, "__name__": "c4d_remote_executor_preview_probe"}
with open(plugin_path, "r", encoding="utf-8") as handle:
    exec(compile(handle.read(), plugin_path, "exec"), namespace)
payload = json.loads(namespace["execute_json_request"]({
    "request_id": "preview-probe",
    "code": "_result = {'preview_requested': True}",
    "verify": {"snapshot": True, "preview": True},
}))
assert payload["ok"] is True
assert payload["verification"]["preview"]["file_size"] > 0
print(json.dumps({"ok": True, "test": "json_preview_module", "result": payload["verification"]["preview"]}, sort_keys=True))
