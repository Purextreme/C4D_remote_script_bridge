import c4d

doc = c4d.documents.GetActiveDocument()
for name in ("__VERIFY_E2E_CUBE_RENAMED__", "__VERIFY_E2E_CUBE__", "__VERIFY_E2E_GROUP__"):
    obj = doc.SearchObject(name)
    if obj:
        obj.Remove()
material = doc.SearchMaterial("__VERIFY_E2E_MATERIAL__")
if material:
    material.Remove()
c4d.EventAdd()
