import c4d


doc = c4d.documents.GetActiveDocument()
target = doc.SearchObject("__VERIFY_CUBE__")
doc.SetActiveObject(target, c4d.SELECTION_NEW)
c4d.EventAdd()
_result = {"selected": target.GetName()}
