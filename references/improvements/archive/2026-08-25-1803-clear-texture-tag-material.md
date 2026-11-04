# Clear a TextureTag material reference

- Status: candidate
- Observed: 2026-08-25
- Cinema 4D: 2024.5.1
- Area: API

## Context

Temporarily detach a material from an existing TextureTag and restore it later.

## Failed approach

`tag.SetMaterial(None)` raised `TypeError: argument 1 must be c4d.BaseMaterial, not None`.

## Working approach

Clear the parameter with `tag[c4d.TEXTURETAG_MATERIAL] = None`, then restore the saved material with `tag.SetMaterial(material)`.

## Evidence

An isolated temporary-document regression returned `ok: true`, ran on the main thread, rendered two frames successfully, and restored the original material type and single-tag count.

## Scope

Verified only in Cinema 4D 2024.5.1. This can be reviewed for inclusion in the TextureTag API guidance.
