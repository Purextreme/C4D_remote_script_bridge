import hashlib
import json
import os
import tempfile
import time

import c4d


started = time.perf_counter()
warnings = []
temp_doc = c4d.documents.BaseDocument()
path = os.path.join(tempfile.gettempdir(), "c4d_bridge_verification_preview.png")
try:
    cube = c4d.BaseObject(c4d.Ocube)
    cube.SetName("Preview_Cube")
    temp_doc.InsertObject(cube)
    camera = c4d.BaseObject(c4d.Ocamera)
    camera.SetAbsPos(c4d.Vector(350, 250, 350))
    temp_doc.InsertObject(camera)
    temp_doc.GetActiveBaseDraw().SetSceneCamera(camera)
    render_data = temp_doc.GetActiveRenderData()
    settings = render_data.GetData()
    settings[c4d.RDATA_XRES] = 320
    settings[c4d.RDATA_YRES] = 180
    bitmap = c4d.bitmaps.BaseBitmap()
    init_result = bitmap.Init(320, 180, 24)
    flags = getattr(c4d, "RENDERFLAGS_EXTERNAL", 0)
    render_result = c4d.documents.RenderDocument(temp_doc, settings, bitmap, flags)
    save_result = bitmap.Save(path, c4d.FILTER_PNG)
    with open(path, "rb") as handle:
        file_hash = hashlib.sha256(handle.read()).hexdigest()
    result = {
        "base_bitmap_init": init_result,
        "render_result": render_result,
        "save_result": save_result,
        "path": path,
        "width": bitmap.GetBw(),
        "height": bitmap.GetBh(),
        "file_size": os.path.getsize(path),
        "sha256": file_hash,
        "renderflags_external": flags,
        "previewrender_flag_available": hasattr(c4d, "RENDERFLAGS_PREVIEWRENDER"),
    }
    payload = {"ok": os.path.getsize(path) > 0, "test": "render_preview", "duration_ms": round((time.perf_counter() - started) * 1000, 3), "result": result, "warnings": warnings, "error": None}
except Exception as exc:
    payload = {"ok": False, "test": "render_preview", "duration_ms": round((time.perf_counter() - started) * 1000, 3), "result": {}, "warnings": warnings, "error": {"type": type(exc).__name__, "message": str(exc)}}
finally:
    c4d.documents.KillDocument(temp_doc)

print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
