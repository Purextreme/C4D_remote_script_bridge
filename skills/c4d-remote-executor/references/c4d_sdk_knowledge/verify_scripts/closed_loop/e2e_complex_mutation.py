import c4d


doc = c4d.documents.GetActiveDocument()
cube = doc.SearchObject("__VERIFY_CUBE__")
sphere = doc.SearchObject("__VERIFY_SPHERE__")
cylinder = doc.SearchObject("__VERIFY_CYLINDER__")
if not all((cube, sphere, cylinder)):
    raise RuntimeError("complex verification scene is incomplete")

cube.SetRelPos(c4d.Vector(-220, 40, 30))
cube.SetRenderMode(c4d.MODE_OFF)
sphere.SetName("__VERIFY_SPHERE_RENAMED__")
cylinder.Remove()
cylinder.InsertUnder(cube)
c4d.EventAdd()
_result = {"mutated": True}
