import c4d


temp_doc = c4d.documents.BaseDocument()
parent = c4d.BaseObject(c4d.Onull)
parent.SetRelPos(c4d.Vector(100, 0, 0))
child = c4d.BaseObject(c4d.Ocube)
child.SetRelPos(c4d.Vector(20, 0, 0))
temp_doc.InsertObject(parent)
temp_doc.InsertObject(child)
before = child.GetMg().off
child.InsertUnder(parent)
after = child.GetMg().off
_result = {
    "before": [before.x, before.y, before.z],
    "after": [after.x, after.y, after.z],
    "preserved": before == after,
}
