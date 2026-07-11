import json
import c4d


print(json.dumps({
    "c4d_camera_constants": sorted(name for name in dir(c4d) if "CAMERA" in name and ("RDATA" in name or "RENDER" in name)),
    "document_camera_methods": sorted(name for name in dir(c4d.documents.BaseDocument) if "Camera" in name),
    "basedraw_camera_methods": sorted(name for name in dir(c4d.BaseDraw) if "Camera" in name),
    "render_flags": {name: getattr(c4d, name) for name in dir(c4d) if name.startswith("RENDERFLAGS_")},
}, sort_keys=True))
