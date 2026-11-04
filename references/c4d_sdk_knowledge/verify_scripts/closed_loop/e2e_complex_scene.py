import c4d


doc = c4d.documents.GetActiveDocument()
root = c4d.BaseObject(c4d.Onull)
root.SetName("__VERIFY_COMPLEX_ROOT__")
doc.InsertObject(root)

for index, position in enumerate(((-180, 0, 0), (0, 60, 0), (180, 0, 0))):
    obj = c4d.BaseObject((c4d.Ocube, c4d.Osphere, c4d.Ocylinder)[index])
    obj.SetName(("__VERIFY_CUBE__", "__VERIFY_SPHERE__", "__VERIFY_CYLINDER__")[index])
    obj.SetRelPos(c4d.Vector(*position))
    doc.InsertObject(obj, root)
    obj.MakeTag(c4d.Tphong)

material = c4d.BaseMaterial(c4d.Mmaterial)
material.SetName("__VERIFY_BLUE_MATERIAL__")
material[c4d.MATERIAL_COLOR_COLOR] = c4d.Vector(0.05, 0.25, 0.8)
doc.InsertMaterial(material)
sphere = doc.SearchObject("__VERIFY_SPHERE__")
texture_tag = sphere.MakeTag(c4d.Ttexture)
texture_tag.SetMaterial(material)

floor = c4d.BaseObject(c4d.Oplane)
floor.SetName("__VERIFY_FLOOR__")
floor.SetRelPos(c4d.Vector(0, -110, 0))
floor.SetRelScale(c4d.Vector(5, 1, 5))
doc.InsertObject(floor)

light = c4d.BaseObject(c4d.Olight)
light.SetName("__VERIFY_KEY_LIGHT__")
light.SetRelPos(c4d.Vector(250, 350, 300))
light[c4d.LIGHT_BRIGHTNESS] = 1.4
doc.InsertObject(light)

doc.SetActiveObject(sphere, c4d.SELECTION_NEW)
c4d.EventAdd()
_result = {"root": root.GetName(), "child_count": len(root.GetChildren())}
