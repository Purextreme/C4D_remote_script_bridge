"""Pre-mutation document backups for the C4D Remote Executor."""

import hashlib
import json
import os
import re
import time
import uuid

import c4d


OPERATION_TTL_SECONDS = 24 * 60 * 60
_protected_operations = {}


def _node_id(node):
    if node is None:
        return None
    if hasattr(node, "GetGUID"):
        return str(node.GetGUID())
    return "session-%x" % id(node)


def _object_count(doc):
    count = 0
    first = doc.GetFirstObject()
    stack = [first] if first else []
    while stack:
        obj = stack.pop()
        count += 1
        sibling = obj.GetNext()
        child = obj.GetDown()
        if sibling:
            stack.append(sibling)
        if child:
            stack.append(child)
    return count


def _document_summary(doc):
    return {
        "objects": _object_count(doc),
        "materials": len(doc.GetMaterials()),
    }


def _document_state(doc):
    camera = doc.GetActiveBaseDraw().GetSceneCamera(doc)
    return {
        "active_document": c4d.documents.GetActiveDocument() == doc,
        "name": doc.GetDocumentName(),
        "path": doc.GetDocumentPath(),
        "changed": bool(doc.GetChanged()),
        "time": doc.GetTime().Get(),
        "selection": [
            _node_id(obj)
            for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)
        ],
        "camera": _node_id(camera),
    }


def _state_changes(before, after):
    return [key for key in sorted(before) if before[key] != after.get(key)]


def _safe_name(value):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value or "Untitled")
    value = value.strip(" ._") or "Untitled"
    return value[:80]


def _document_key(doc):
    identity = "%s|%s" % (doc.GetDocumentPath(), doc.GetDocumentName())
    if not doc.GetDocumentPath():
        for record in _protected_operations.values():
            cached_document = record.get("_document")
            try:
                if cached_document is not None and cached_document == doc:
                    return record["document_key"]
            except Exception:
                continue
        identity += "|session-%x" % id(doc)
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]


def _default_backup_root():
    preferences = c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)
    return os.path.join(preferences, "c4d_remote_executor_backups")


def _hash_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _validate_backup(path, expected_summary):
    if not os.path.isfile(path):
        raise RuntimeError("backup file was not created")
    size = os.path.getsize(path)
    if size <= 0:
        raise RuntimeError("backup file is empty")

    active_document = c4d.documents.GetActiveDocument()
    loaded = None
    try:
        flags = c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS
        loaded = c4d.documents.LoadDocument(path, flags, None)
        if loaded is None:
            raise RuntimeError("backup could not be reopened")
        actual_summary = _document_summary(loaded)
        if actual_summary != expected_summary:
            raise RuntimeError(
                "backup summary mismatch: expected=%r actual=%r" %
                (expected_summary, actual_summary)
            )
        return actual_summary
    finally:
        if loaded is not None:
            c4d.documents.KillDocument(loaded)
        if active_document is not None:
            c4d.documents.SetActiveDocument(active_document)


def _prune_operation_cache(now):
    expired = []
    for key, record in _protected_operations.items():
        backup = record.get("backup") or {}
        if (now - record.get("created_at", 0.0) > OPERATION_TTL_SECONDS or
                not os.path.isfile(backup.get("path", ""))):
            expired.append(key)
    for key in expired:
        _protected_operations.pop(key, None)


def protect_document(doc, operation_id, backup_root=None, request_id=None):
    """Create and validate one backup per document and logical operation."""
    if not c4d.threading.GeIsMainThread():
        raise RuntimeError("document protection must run on the C4D main thread")
    if doc is None:
        raise RuntimeError("there is no active document to protect")
    if not isinstance(operation_id, str) or not operation_id.strip():
        raise ValueError("operation_id must be a non-empty string")

    now = time.time()
    _prune_operation_cache(now)
    document_key = _document_key(doc)
    cache_key = (document_key, operation_id)
    cached = _protected_operations.get(cache_key)
    if cached is None:
        for record in _protected_operations.values():
            if record.get("operation_id") != operation_id:
                continue
            cached_document = record.get("_document")
            try:
                if cached_document is not None and cached_document == doc:
                    cached = record
                    break
            except Exception:
                continue
    if cached is not None:
        result = dict(cached)
        result["reused"] = True
        result.pop("created_at", None)
        result.pop("_document", None)
        return result

    root = os.path.abspath(os.path.expanduser(backup_root or _default_backup_root()))
    document_root = os.path.join(root, document_key)
    os.makedirs(document_root, exist_ok=True)

    source_name = doc.GetDocumentName() or "Untitled.c4d"
    source_stem = os.path.splitext(source_name)[0]
    timestamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    milliseconds = int((now % 1.0) * 1000)
    operation_digest = hashlib.sha256(operation_id.encode("utf-8")).hexdigest()[:10]
    unique = uuid.uuid4().hex[:8]
    filename = "%s__%s-%03d__%s__%s.c4d" % (
        _safe_name(source_stem), timestamp, milliseconds, operation_digest, unique,
    )
    final_path = os.path.join(document_root, filename)
    partial_path = final_path[:-4] + ".partial.c4d"
    manifest_path = final_path + ".json"
    manifest_partial_path = manifest_path + ".partial"

    before_state = _document_state(doc)
    expected_summary = _document_summary(doc)
    try:
        flags = (
            c4d.SAVEDOCUMENTFLAGS_AUTOSAVE |
            c4d.SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST
        )
        saved = c4d.documents.SaveDocument(
            doc, partial_path, flags, c4d.FORMAT_C4DEXPORT
        )
        if not saved:
            raise RuntimeError("SaveDocument returned false")

        validated_summary = _validate_backup(partial_path, expected_summary)
        after_state = _document_state(doc)
        changes = _state_changes(before_state, after_state)
        if changes:
            raise RuntimeError("backup changed active document state: %s" % changes)

        os.replace(partial_path, final_path)
        backup = {
            "path": os.path.abspath(final_path),
            "manifest_path": os.path.abspath(manifest_path),
            "bytes": os.path.getsize(final_path),
            "sha256": _hash_file(final_path),
            "validated": True,
            "summary": validated_summary,
        }
        manifest = {
            "version": 1,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)),
            "request_id": request_id,
            "operation_id": operation_id,
            "document": {
                "name": before_state["name"],
                "path": before_state["path"],
                "changed": before_state["changed"],
                "key": document_key,
            },
            "backup": backup,
        }
        with open(manifest_partial_path, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(manifest_partial_path, manifest_path)

        result = {
            "ok": True,
            "operation_id": operation_id,
            "document_key": document_key,
            "reused": False,
            "backup": backup,
            "created_at": now,
            "_document": doc,
        }
        _protected_operations[cache_key] = result
        response = dict(result)
        response.pop("created_at", None)
        response.pop("_document", None)
        return response
    except Exception:
        for candidate in (partial_path, manifest_partial_path):
            try:
                if os.path.isfile(candidate):
                    os.remove(candidate)
            except OSError:
                pass
        raise
