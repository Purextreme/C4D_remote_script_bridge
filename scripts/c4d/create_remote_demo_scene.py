import math

import c4d


PREFIX = "Remote_Demo_"


def iter_objects(root):
    obj = root
    while obj is not None:
        yield obj
        child = obj.GetDown()
        if child is not None:
            for child_obj in iter_objects(child):
                yield child_obj
        obj = obj.GetNext()


def remove_existing(doc):
    objects = list(iter_objects(doc.GetFirstObject()))
    for obj in objects:
        if obj.GetName().startswith(PREFIX):
            doc.AddUndo(c4d.UNDOTYPE_DELETEOBJ, obj)
            obj.Remove()

    mat = doc.GetFirstMaterial()
    while mat is not None:
        next_mat = mat.GetNext()
        if mat.GetName().startswith(PREFIX):
            doc.AddUndo(c4d.UNDOTYPE_DELETEOBJ, mat)
            mat.Remove()
        mat = next_mat


def make_material(doc, name, color):
    mat = c4d.BaseMaterial(c4d.Mmaterial)
    mat.SetName(PREFIX + name)
    mat[c4d.MATERIAL_COLOR_COLOR] = color
    doc.InsertMaterial(mat)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, mat)
    return mat


def add_texture_tag(doc, obj, mat):
    tag = c4d.TextureTag()
    tag.SetMaterial(mat)
    obj.InsertTag(tag)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, tag)


def add_object(doc, type_id, name, pos, scale, mat):
    obj = c4d.BaseObject(type_id)
    obj.SetName(PREFIX + name)
    obj.SetAbsPos(pos)
    obj.SetAbsScale(scale)
    doc.InsertObject(obj)
    doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, obj)
    add_texture_tag(doc, obj, mat)
    return obj


def main():
    doc = c4d.documents.GetActiveDocument()
    doc.StartUndo()
    try:
        remove_existing(doc)

        red = make_material(doc, "Red", c4d.Vector(1.0, 0.12, 0.08))
        blue = make_material(doc, "Blue", c4d.Vector(0.08, 0.28, 1.0))
        green = make_material(doc, "Green", c4d.Vector(0.1, 0.75, 0.25))
        yellow = make_material(doc, "Yellow", c4d.Vector(1.0, 0.78, 0.08))

        add_object(
            doc, c4d.Ocube, "Cube", c4d.Vector(-220, 0, 0),
            c4d.Vector(1.2, 1.2, 1.2), red,
        )
        add_object(
            doc, c4d.Osphere, "Sphere", c4d.Vector(0, 0, 0),
            c4d.Vector(1.1, 1.1, 1.1), blue,
        )
        add_object(
            doc, c4d.Ocone, "Cone", c4d.Vector(220, 0, 0),
            c4d.Vector(1.0, 1.35, 1.0), green,
        )

        floor = add_object(
            doc, c4d.Oplane, "Plane", c4d.Vector(0, -105, 0),
            c4d.Vector(5.0, 1.0, 2.8), yellow,
        )
        doc.AddUndo(c4d.UNDOTYPE_CHANGE, floor)
        floor[c4d.PRIM_PLANE_WIDTH] = 520
        floor[c4d.PRIM_PLANE_HEIGHT] = 300

        light = c4d.BaseObject(c4d.Olight)
        light.SetName(PREFIX + "Key_Light")
        light.SetAbsPos(c4d.Vector(-300, 420, -250))
        doc.InsertObject(light)
        doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, light)

        camera = c4d.BaseObject(c4d.Ocamera)
        camera.SetName(PREFIX + "Camera")
        camera.SetAbsPos(c4d.Vector(0, 230, -650))
        camera.SetAbsRot(c4d.Vector(math.radians(-20), 0, 0))
        doc.InsertObject(camera)
        doc.AddUndo(c4d.UNDOTYPE_NEWOBJ, camera)
        doc.SetActiveObject(camera)

        base_draw = doc.GetActiveBaseDraw()
        if base_draw is not None:
            base_draw.SetSceneCamera(camera)
    finally:
        doc.EndUndo()
        c4d.EventAdd()


main()
