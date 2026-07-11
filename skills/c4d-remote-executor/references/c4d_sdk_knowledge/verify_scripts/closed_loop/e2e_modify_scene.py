import c4d

doc = c4d.documents.GetActiveDocument()
cube = doc.SearchObject("__VERIFY_E2E_CUBE__")
group = doc.SearchObject("__VERIFY_E2E_GROUP__")
cube.SetName("__VERIFY_E2E_CUBE_RENAMED__")
cube.SetRelPos(c4d.Vector(100, 20, -30))
cube.SetEditorMode(c4d.MODE_OFF)
cube.Remove()
doc.InsertObject(cube, None, group)
cube.MakeTag(c4d.Tphong)
c4d.EventAdd()
