import json
import os
import threading

import c4d


plugin_path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                           "plugins", "remote_executor", "remote_executor.pyp")
namespace = {"__file__": plugin_path, "__name__": "c4d_remote_executor_probe"}
with open(plugin_path, "r", encoding="utf-8") as handle:
    exec(compile(handle.read(), plugin_path, "exec"), namespace)

diag = namespace["diagnostics"](threading.get_ident())
diag["dispatcher_thread_id"] = threading.get_ident()
diag["is_main_thread"] = c4d.threading.GeIsMainThread()
response = namespace["execute_json_request"]({
    "request_id": "protocol-probe",
    "code": "print('JSON_PROTOCOL_STDOUT')\n_result = {'value': 42}",
    "verify": {"snapshot": True, "detailed": False, "assertions": [{"type": "object_count", "expected": 0}]},
}, diag)
payload = json.loads(response)
assert payload["request_id"] == "protocol-probe"
assert payload["ok"] is True
assert payload["stdout"] == "JSON_PROTOCOL_STDOUT\n"
assert payload["result"] == {"value": 42}
assert payload["verification"]["assertions"]["passed"] is True
assert payload["verification"]["before"]["scene_hash"] == payload["verification"]["after"]["scene_hash"]
print(json.dumps({"ok": True, "test": "json_protocol_module", "result": payload}, sort_keys=True))
