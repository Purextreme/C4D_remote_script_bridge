"""Run via the bridge with --no-protect --no-snapshot (detached test objects)."""

import c4d


document = c4d.documents.BaseDocument()
obj = c4d.PolygonObject(4, 1)
obj.SetAllPoints([
    c4d.Vector(0, 0, 0), c4d.Vector(1, 0, 0),
    c4d.Vector(1, 1, 0), c4d.Vector(0, 1, 0),
])
obj.SetPolygon(0, c4d.CPolygon(0, 1, 2, 3))
document.InsertObject(obj)

material = c4d.BaseMaterial(c4d.Mmaterial)
document.InsertMaterial(material)
texture = c4d.TextureTag()
obj.InsertTag(texture)
texture.SetMaterial(material)
try:
    texture.SetMaterial(None)
except TypeError:
    pass
else:
    raise AssertionError('SetMaterial(None) unexpectedly succeeded.')
texture[c4d.TEXTURETAG_MATERIAL] = None
assert texture.GetMaterial() is None
texture.SetMaterial(material)
assert texture.GetMaterial() == material

colors = c4d.VertexColorTag(obj.GetPolygonCount())
assert colors.SetPerPointMode(False) is False
obj.InsertTag(colors)
assert colors.SetPerPointMode(False)
assert not colors.IsPerPointColor()
assert colors.GetDataCount() == obj.GetPolygonCount()
assert colors.GetDataAddressW() is not None
_result = {'texture_clear_and_restore': True, 'polygon_corner_entries': colors.GetDataCount()}
