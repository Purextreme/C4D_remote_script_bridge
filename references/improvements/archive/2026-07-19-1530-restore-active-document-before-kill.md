# Restore active document before killing a background document

- Status: candidate
- Observed: 2026-07-19
- Cinema 4D: 2024.5.1
- Area: bridge

## Context

A background-loaded template document was temporarily made active while several isolated previews were captured. The template was then destroyed before the original document was explicitly reactivated.

## Failed approach

```python
c4d.documents.KillDocument(template_doc)
```

The next bridge verification snapshot failed with `AttributeError: 'NoneType' object has no attribute 'GetFirstObject'` because `GetActiveDocument()` returned `None`.

## Working approach

Keep a reference to the original document and restore it explicitly before cleanup:

```python
c4d.documents.SetActiveDocument(original_doc)
c4d.documents.KillDocument(template_doc)
```

If the active document is already `None`, send one recovery request with verification snapshots disabled, enumerate `GetFirstDocument()`, and call `SetActiveDocument()` on the intended open document.

## Evidence

The recovery request returned `ok: true`, `execution_ok: true`, `diagnostics.is_main_thread: true`, and reported the intended document as restored. The next normal bridge request completed with `ok: true`.

## Scope

Observed with Bridge v2 and Cinema 4D 2024.5.1. A focused regression should determine whether restoring before versus after `KillDocument()` is required in all temporary-document flows.
