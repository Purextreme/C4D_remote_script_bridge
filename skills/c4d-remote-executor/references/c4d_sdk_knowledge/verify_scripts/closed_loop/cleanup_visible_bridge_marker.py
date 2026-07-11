import c4d

doc = c4d.documents.GetActiveDocument()
obj = doc.SearchObject("Bridge_Verification_Visible")
removed = obj is not None
if obj:
    obj.Remove()
doc.SetActiveObject(None, c4d.SELECTION_NEW)
c4d.EventAdd()
_result = {"removed": removed}
