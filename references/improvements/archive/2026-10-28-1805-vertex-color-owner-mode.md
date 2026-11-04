# Attach a vertex color tag before changing its storage mode

- Status: candidate
- Observed: 2026-10-28
- Cinema 4D: 2024.5.1
- Area: call-order

## Context

Create polygon-corner vertex colors on a fresh PolygonObject on Cinema 4D's main thread.

## Failed approach

Calling `SetPerPointMode(False)` on a newly allocated, unattached `VertexColorTag` returned `False`. The tag remained in per-point mode. Ignoring this result and subsequently calling raw polygon-corner setters is unsafe; the wrong storage mode was observed before a native viewport crash in a larger operation. The unsafe write was not repeated for diagnosis.

## Working approach

```python
tag = c4d.VertexColorTag(obj.GetPolygonCount())
obj.InsertTag(tag)
assert tag.SetPerPointMode(False)
assert not tag.IsPerPointColor()
assert tag.GetDataCount() == obj.GetPolygonCount()
handle = tag.GetDataAddressW()  # Acquire after storage conversion.
# SetPolygon calls may now use polygon-corner storage.
```

Do not retain a data handle across storage mode changes. Abort on a failed conversion instead of continuing with raw writes.

## Evidence

`probe_incremental_mesh.py` tested geometry, Phong, UV channels, normals, and vertex colors in separate requests in a temporary document. Attaching the tag first made conversion return `True`; mode and count assertions passed. Polygon-corner color readbacks, hardware viewport evaluation, save, detached reload, and reloaded color readbacks passed. Bridge responses reported `ok: true` and `diagnostics.is_main_thread: true`.

## Scope

Observed on 2024.5.1 only. This confirms the call-order failure and a working alternative, but does not prove that it explains every earlier native crash. Consider a future focused regression in the tag API knowledge after independent review.
