import json
import c4d

doc = c4d.documents.GetActiveDocument()
removed = 0
while True:
    obj = doc.SearchObject("__VERIFY_ROLLBACK_TEMP__")
    if obj is None:
        break
    obj.Remove()
    removed += 1
c4d.EventAdd()
print(json.dumps({"ok": True, "test": "cleanup_active_document", "result": {"removed": removed}}))
