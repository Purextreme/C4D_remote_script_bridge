import json
import math
import os
import tempfile
import time

import c4d


def descendants(first):
    result = []
    obj = first
    while obj:
        result.append(obj)
        result.extend(descendants(obj.GetDown()))
        obj = obj.GetNext()
    return result


def world_bounds(objects):
    minimum = c4d.Vector(float("inf"))
    maximum = c4d.Vector(float("-inf"))
    found = False
    for obj in objects:
        center = obj.GetMp()
        radius = obj.GetRad()
        matrix = obj.GetMg()
        for x in (-radius.x, radius.x):
            for y in (-radius.y, radius.y):
                for z in (-radius.z, radius.z):
                    point = matrix * (center + c4d.Vector(x, y, z))
                    minimum.x = min(minimum.x, point.x)
                    minimum.y = min(minimum.y, point.y)
                    minimum.z = min(minimum.z, point.z)
                    maximum.x = max(maximum.x, point.x)
                    maximum.y = max(maximum.y, point.y)
                    maximum.z = max(maximum.z, point.z)
                    found = True
    if not found:
        raise ValueError("no object bounds")
    return (minimum + maximum) * 0.5, (maximum - minimum) * 0.5


def camera_matrix(position, target):
    z_axis = (target - position).GetNormalized()
    up = c4d.Vector(0, 1, 0)
    if abs(z_axis * up) > 0.999:
        up = c4d.Vector(0, 0, 1)
    x_axis = up.Cross(z_axis).GetNormalized()
    y_axis = z_axis.Cross(x_axis).GetNormalized()
    return c4d.Matrix(position, x_axis, y_axis, z_axis)


started = time.perf_counter()
doc = c4d.documents.GetActiveDocument()
group = doc.SearchObject("Bridge_Verification_Visible")
if group is None:
    raise ValueError("visible marker is missing")

base_draw = doc.GetActiveBaseDraw()
old_camera = base_draw.GetSceneCamera(doc)
old_selection = doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)
before_count = len(descendants(doc.GetFirstObject()))
camera = None
path = os.path.join(tempfile.gettempdir(), "c4d_bridge_bbox_preview.png")
try:
    center, radius = world_bounds([group] + descendants(group.GetDown()))
    extent = max(radius.x, radius.y, radius.z, 1.0)
    fov = math.radians(36.0)
    distance = extent * 1.25 / math.tan(fov * 0.5)
    position = center + c4d.Vector(distance * 0.8, distance * 0.55, distance)

    camera = c4d.BaseObject(c4d.Ocamera)
    camera.SetName("__VERIFY_PREVIEW_CAMERA__")
    camera[c4d.CAMERAOBJECT_FOV] = fov
    doc.InsertObject(camera)
    camera.SetMg(camera_matrix(position, center))
    base_draw.SetSceneCamera(camera)

    settings = doc.GetActiveRenderData().GetData()
    settings[c4d.RDATA_XRES] = 640
    settings[c4d.RDATA_YRES] = 360
    bitmap = c4d.bitmaps.BaseBitmap()
    bitmap.Init(640, 360, 24)
    render_result = c4d.documents.RenderDocument(doc, settings, bitmap, c4d.RENDERFLAGS_EXTERNAL)
    save_result = bitmap.Save(path, c4d.FILTER_PNG)
    result = {
        "path": path,
        "center": [center.x, center.y, center.z],
        "radius": [radius.x, radius.y, radius.z],
        "camera_position": [position.x, position.y, position.z],
        "render_result": render_result,
        "save_result": save_result,
        "file_size": os.path.getsize(path),
    }
finally:
    base_draw.SetSceneCamera(old_camera)
    if camera:
        camera.Remove()
    doc.SetActiveObject(None, c4d.SELECTION_NEW)
    for obj in old_selection:
        doc.SetActiveObject(obj, c4d.SELECTION_ADD)
    c4d.EventAdd()

after_count = len(descendants(doc.GetFirstObject()))
print(json.dumps({
    "ok": before_count == after_count,
    "test": "bbox_preview_active",
    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
    "result": result,
    "state_restored": {"object_count": before_count == after_count},
}, sort_keys=True))
