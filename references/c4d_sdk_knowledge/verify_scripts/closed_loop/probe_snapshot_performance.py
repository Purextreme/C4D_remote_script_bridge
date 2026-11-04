import importlib.util
import json
import os
import time
import c4d

path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                    "plugins", "remote_executor", "verification_core.py")
spec = importlib.util.spec_from_file_location("verification_core_perf", path)
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

results = []
for count in (10, 100, 1000, 5000):
    doc = c4d.documents.BaseDocument()
    for index in range(count):
        obj = c4d.BaseObject(c4d.Onull)
        obj.SetName("Perf_%05d" % index)
        doc.InsertObject(obj)
    started = time.perf_counter()
    snapshot = core.scene_snapshot(doc, detailed=False)
    duration_ms = (time.perf_counter() - started) * 1000
    json_size = len(json.dumps(snapshot, separators=(",", ":")).encode("utf-8"))
    results.append({"objects": count, "duration_ms": round(duration_ms, 3), "json_bytes": json_size})
    c4d.documents.KillDocument(doc)

print(json.dumps({"ok": True, "test": "snapshot_performance", "result": results}, sort_keys=True))
