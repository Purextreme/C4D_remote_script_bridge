"""Run via the bridge with --no-protect --no-snapshot on a test document."""

import c4d


original = c4d.documents.GetActiveDocument()
if original is None or original.GetFirstObject() is None:
    raise RuntimeError('Open a test document with at least one object first.')
other_wrapper = c4d.documents.GetActiveDocument()
assert original == other_wrapper and original is not other_wrapper

temporary = c4d.documents.BaseDocument()
temporary.InsertObject(c4d.BaseObject(c4d.Ocube))
c4d.documents.InsertBaseDocument(temporary)
try:
    c4d.documents.SetActiveDocument(temporary)
    draw = temporary.GetActiveBaseDraw()
    camera = draw.GetEditorCamera()
    scene_camera = draw.GetSceneCamera(temporary)
    assert scene_camera is None or scene_camera == camera, repr(scene_camera)
    assert camera[c4d.CAMERA_PROJECTION] == c4d.Pperspective
    fov = camera[c4d.CAMERAOBJECT_FOV]
    assert 0.0 < fov < 3.141593
    target = camera.GetMg()
    target.off += c4d.Vector(100, 0, 0)
    camera.SetMg(target)
    error = (camera.GetMg().off - target.off).GetLength()
    assert error < 1e-6
finally:
    c4d.documents.SetActiveDocument(original)
    c4d.documents.KillDocument(temporary)
    c4d.EventAdd()

assert c4d.documents.GetActiveDocument() == original
_result = {
    'different_wrappers_compare_equal': True,
    'restored_original': True,
    'editor_camera_fov_radians': fov,
    'editor_camera_position_error': error,
}
