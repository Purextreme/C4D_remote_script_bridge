"""Isolated preview rendering helpers for Cinema 4D."""

import math
import os
import time

import c4d


def _walk(first):
    result = []
    stack = [first] if first else []
    while stack:
        obj = stack.pop()
        result.append(obj)
        sibling = obj.GetNext()
        child = obj.GetDown()
        if sibling:
            stack.append(sibling)
        if child:
            stack.append(child)
    return result


def _world_bounds(objects):
    minimum = c4d.Vector(float("inf"))
    maximum = c4d.Vector(float("-inf"))
    found = False
    for obj in objects:
        center = obj.GetMp()
        radius = obj.GetRad()
        matrix = obj.GetMg()
        if radius.GetLength() == 0:
            point = matrix * center
            corners = [point]
        else:
            corners = [matrix * (center + c4d.Vector(x, y, z))
                       for x in (-radius.x, radius.x)
                       for y in (-radius.y, radius.y)
                       for z in (-radius.z, radius.z)]
        for point in corners:
            minimum.x = min(minimum.x, point.x)
            minimum.y = min(minimum.y, point.y)
            minimum.z = min(minimum.z, point.z)
            maximum.x = max(maximum.x, point.x)
            maximum.y = max(maximum.y, point.y)
            maximum.z = max(maximum.z, point.z)
            found = True
    if not found:
        raise ValueError("no objects to frame")
    return (minimum + maximum) * 0.5, (maximum - minimum) * 0.5


def _camera_matrix(position, target):
    z_axis = (target - position).GetNormalized()
    up = c4d.Vector(0, 1, 0)
    if abs(z_axis * up) > 0.999:
        up = c4d.Vector(0, 0, 1)
    x_axis = up.Cross(z_axis).GetNormalized()
    y_axis = z_axis.Cross(x_axis).GetNormalized()
    return c4d.Matrix(position, x_axis, y_axis, z_axis)


def render_preview(path, objects=None, width=1024, height=1024, margin=1.25, renderer="viewport"):
    """Render a framed preview and restore document UI state."""
    started = time.perf_counter()
    doc = c4d.documents.GetActiveDocument()
    objects = list(objects or _walk(doc.GetFirstObject()))
    if not objects:
        raise ValueError("active document has no objects")
    center, radius = _world_bounds(objects)
    extent = max(radius.x, radius.y, radius.z, 1.0)
    fov = math.radians(36.0)
    distance = extent * margin / math.tan(fov * 0.5)
    base_draw = doc.GetActiveBaseDraw()
    projection = base_draw[c4d.BASEDRAW_DATA_PROJECTION]
    positions = {
        c4d.Pfront: center + c4d.Vector(0, 0, -distance),
        c4d.Pback: center + c4d.Vector(0, 0, distance),
        c4d.Pleft: center + c4d.Vector(-distance, 0, 0),
        c4d.Pright: center + c4d.Vector(distance, 0, 0),
        c4d.Ptop: center + c4d.Vector(0, distance, 0),
        c4d.Pbottom: center + c4d.Vector(0, -distance, 0),
    }
    position = positions.get(projection, center + c4d.Vector(distance * 0.8, distance * 0.55, distance))
    projected_sizes = {
        c4d.Pfront: (radius.x * 2.0, radius.y * 2.0),
        c4d.Pback: (radius.x * 2.0, radius.y * 2.0),
        c4d.Pleft: (radius.z * 2.0, radius.y * 2.0),
        c4d.Pright: (radius.z * 2.0, radius.y * 2.0),
        c4d.Ptop: (radius.x * 2.0, radius.z * 2.0),
        c4d.Pbottom: (radius.x * 2.0, radius.z * 2.0),
    }
    old_camera = base_draw.GetSceneCamera(doc)
    old_selection = doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)
    camera = None
    try:
        camera = c4d.BaseObject(c4d.Ocamera)
        camera.SetName("__C4D_REMOTE_PREVIEW_CAMERA__")
        camera[c4d.CAMERAOBJECT_FOV] = fov
        camera[c4d.CAMERA_PROJECTION] = c4d.Pparallel if projection in projected_sizes else projection
        if projection in projected_sizes:
            frame_width, frame_height = projected_sizes[projection]
            inverse_aspect = float(height) / float(width)
            camera[c4d.CAMERA_ZOOM] = min(
                1024.0 / max(frame_width * margin, 1.0),
                1024.0 / max(frame_height * margin, 1.0) * inverse_aspect,
            )
        doc.InsertObject(camera)
        camera.SetMg(_camera_matrix(position, center))
        base_draw.SetSceneCamera(camera)

        render_engines = {
            "viewport": c4d.RDATA_RENDERENGINE_PREVIEWHARDWARE,
            "standard": c4d.RDATA_RENDERENGINE_STANDARD,
        }
        if renderer not in render_engines:
            raise ValueError("unsupported preview renderer: %s" % renderer)
        settings = doc.GetActiveRenderData().GetDataInstance().GetClone(c4d.COPYFLAGS_NONE)
        settings[c4d.RDATA_RENDERENGINE] = render_engines[renderer]
        settings[c4d.RDATA_XRES] = width
        settings[c4d.RDATA_YRES] = height
        # The bitmap is saved explicitly below. Never use the scene output settings.
        settings[c4d.RDATA_GLOBALSAVE] = False
        settings[c4d.RDATA_SAVEIMAGE] = False
        settings[c4d.RDATA_MULTIPASS_SAVEIMAGE] = False
        bitmap = c4d.bitmaps.BaseBitmap()
        init_result = bitmap.Init(width, height, 24)
        render_result = c4d.documents.RenderDocument(doc, settings, bitmap, c4d.RENDERFLAGS_EXTERNAL)
        if render_result != c4d.RENDERRESULT_OK:
            raise RuntimeError("preview render failed: %s" % render_result)
        save_result = bitmap.Save(path, c4d.FILTER_PNG)
        if save_result != c4d.IMAGERESULT_OK:
            raise RuntimeError("preview save failed: %s" % save_result)
        return {
            "path": os.path.abspath(path), "width": width, "height": height,
            "file_size": os.path.getsize(path), "duration_ms": round((time.perf_counter() - started) * 1000, 3),
            "bitmap_init": init_result, "render_result": render_result, "save_result": save_result,
            "renderer": renderer,
            "projection": projection,
            "camera_projection": camera[c4d.CAMERA_PROJECTION],
            "camera_zoom": camera[c4d.CAMERA_ZOOM],
            "center": [center.x, center.y, center.z], "radius": [radius.x, radius.y, radius.z],
            "camera_position": [position.x, position.y, position.z],
        }
    finally:
        base_draw.SetSceneCamera(old_camera)
        if camera:
            camera.Remove()
        first = old_selection[0] if old_selection else None
        doc.SetActiveObject(first, c4d.SELECTION_NEW)
        for obj in old_selection[1:]:
            doc.SetActiveObject(obj, c4d.SELECTION_ADD)
        c4d.EventAdd()
