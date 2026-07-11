import json
import time
import c4d


def count_objects(doc):
    count = 0
    obj = doc.GetFirstObject()
    stack = []
    while obj or stack:
        if obj is None:
            obj = stack.pop()
        count += 1
        if obj.GetNext():
            stack.append(obj.GetNext())
        obj = obj.GetDown()
    return count


started = time.perf_counter()
doc = c4d.documents.GetActiveDocument()
before = {
    "object_count": count_objects(doc),
    "frame": doc.GetTime().Get(),
    "selection": [obj.GetName() for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)],
}
error = None
try:
    doc.StartUndo()
    obj = c4d.BaseObject(c4d.Ocube)
    obj.SetName("__VERIFY_ROLLBACK_TEMP__")
    doc.InsertObject(obj)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, obj)
    doc.EndUndo()
    created_count = count_objects(doc)
    undo_result = doc.DoUndo()
    c4d.EventAdd()
except Exception as exc:
    error = {"type": type(exc).__name__, "message": str(exc)}
    temp = doc.SearchObject("__VERIFY_ROLLBACK_TEMP__")
    if temp:
        temp.Remove()
    c4d.EventAdd()
    created_count = None
    undo_result = None

after = {
    "object_count": count_objects(doc),
    "frame": doc.GetTime().Get(),
    "selection": [obj.GetName() for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)],
}
if after["object_count"] != before["object_count"]:
    temp = doc.SearchObject("__VERIFY_ROLLBACK_TEMP__")
    if temp:
        temp.Remove()
        c4d.EventAdd()
print(json.dumps({
    "ok": error is None and before == after,
    "test": "active_document_rollback",
    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
    "result": {"before": before, "after_create_count": created_count, "undo_result": undo_result, "after": after},
    "warnings": [],
    "error": error,
}, sort_keys=True))
