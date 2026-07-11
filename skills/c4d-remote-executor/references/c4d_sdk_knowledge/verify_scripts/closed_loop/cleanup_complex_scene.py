import c4d


doc = c4d.documents.GetActiveDocument()
removed_objects = 0
obj = doc.GetFirstObject()
while obj:
    next_obj = obj.GetNext()
    if obj.GetName().startswith("__VERIFY_"):
        obj.Remove()
        removed_objects += 1
    obj = next_obj

removed_materials = 0
material = doc.GetFirstMaterial()
while material:
    next_material = material.GetNext()
    if material.GetName().startswith("__VERIFY_"):
        material.Remove()
        removed_materials += 1
    material = next_material

doc.SetActiveObject(None, c4d.SELECTION_NEW)
c4d.EventAdd()
_result = {"removed_objects": removed_objects, "removed_materials": removed_materials}
