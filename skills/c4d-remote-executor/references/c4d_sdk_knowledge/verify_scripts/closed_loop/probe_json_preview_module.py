import json
import os
import threading

import c4d

doc = c4d.documents.GetActiveDocument()
group = doc.SearchObject("Bridge_Verification_Visible")
child = group.GetDown() if group else None
second_child = child.GetNext() if child else None
if second_child is None:
    raise ValueError("visible marker scene is missing")
doc.SetActiveObject(child, c4d.SELECTION_NEW)
doc.SetActiveObject(second_child, c4d.SELECTION_ADD)
selection_before = [obj.GetName() for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)]
active_before = doc.GetActiveObject()

plugin_path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                           "plugins", "remote_executor", "remote_executor.pyp")
namespace = {"__file__": plugin_path, "__name__": "c4d_remote_executor_preview_probe"}
with open(plugin_path, "r", encoding="utf-8") as handle:
    exec(compile(handle.read(), plugin_path, "exec"), namespace)
diag = namespace["diagnostics"](threading.get_ident())
diag["dispatcher_thread_id"] = threading.get_ident()
diag["is_main_thread"] = c4d.threading.GeIsMainThread()
payload = json.loads(namespace["execute_json_request"]({
    "request_id": "preview-probe",
    "code": "_result = {'preview_requested': True}",
    "verify": {"snapshot": True, "preview": "viewport"},
}, diag))
assert payload["ok"] is True
assert payload["verification"]["preview"]["file_size"] > 0
active_after = doc.GetActiveObject()
selection_after = [obj.GetName() for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)]
active_names = (active_before.GetName() if active_before else None,
                active_after.GetName() if active_after else None)
assert active_after == active_before, active_names
assert selection_after == selection_before, (selection_before, selection_after)
print(json.dumps({"ok": True, "test": "json_preview_module", "result": payload["verification"]["preview"]}, sort_keys=True))
