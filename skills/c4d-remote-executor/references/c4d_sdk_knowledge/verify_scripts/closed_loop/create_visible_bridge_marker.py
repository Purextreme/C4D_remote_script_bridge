import c4d

doc = c4d.documents.GetActiveDocument()
old = doc.SearchObject("Bridge_Verification_Visible")
if old:
    old.Remove()

group = c4d.BaseObject(c4d.Onull)
group.SetName("Bridge_Verification_Visible")
doc.InsertObject(group)

for index, position in enumerate((-220, 0, 220), 1):
    cube = c4d.BaseObject(c4d.Ocube)
    cube.SetName("Bridge_Test_Cube_%d" % index)
    cube.SetRelPos(c4d.Vector(position, 0, 0))
    cube[c4d.PRIM_CUBE_LEN] = c4d.Vector(140, 140, 140)
    doc.InsertObject(cube, group)

doc.SetActiveObject(group, c4d.SELECTION_NEW)
c4d.EventAdd()
_result = {"created": "Bridge_Verification_Visible", "cube_count": 3}
