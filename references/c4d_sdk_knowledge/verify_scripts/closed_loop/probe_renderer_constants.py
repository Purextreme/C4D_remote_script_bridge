import json
import c4d

doc = c4d.documents.GetActiveDocument()
data = doc.GetActiveRenderData().GetData()
print(json.dumps({
    "current_renderer": data[c4d.RDATA_RENDERENGINE],
    "renderer_constants": {name: getattr(c4d, name) for name in dir(c4d)
                           if name.startswith("RDATA_RENDERENGINE_")},
}, sort_keys=True))
