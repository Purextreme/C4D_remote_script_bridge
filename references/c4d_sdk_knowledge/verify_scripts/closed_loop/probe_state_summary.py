import json
import c4d

doc = c4d.documents.GetActiveDocument()
base_draw = doc.GetActiveBaseDraw()
camera = base_draw.GetSceneCamera(doc)
render_data = doc.GetActiveRenderData().GetDataInstance()
_result = {
    "selection": [obj.GetName() for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_0)],
    "scene_camera": camera.GetName() if camera else None,
    "frame": doc.GetTime().Get(),
    "renderer": render_data[c4d.RDATA_RENDERENGINE],
    "xres": render_data[c4d.RDATA_XRES],
    "yres": render_data[c4d.RDATA_YRES],
    "output_path": render_data[c4d.RDATA_PATH],
}
