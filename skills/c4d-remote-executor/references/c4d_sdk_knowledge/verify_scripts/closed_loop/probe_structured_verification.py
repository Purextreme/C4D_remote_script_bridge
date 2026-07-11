import hashlib
import json
import time
import uuid

import c4d


def vector(value):
    return [round(value.x, 6), round(value.y, 6), round(value.z, 6)]


def matrix(value):
    return [vector(value.off), vector(value.v1), vector(value.v2), vector(value.v3)]


def walk(doc, first, parent_id=None, depth=0):
    result = []
    obj = first
    while obj:
        object_id = str(obj.GetGUID()) if hasattr(obj, "GetGUID") else "session-%x" % id(obj)
        children = []
        child = obj.GetDown()
        while child:
            children.append(str(child.GetGUID()) if hasattr(child, "GetGUID") else "session-%x" % id(child))
            child = child.GetNext()
        result.append({
            "id": object_id,
            "name": obj.GetName(),
            "type_id": obj.GetType(),
            "type_name": obj.GetTypeName(),
            "parent_id": parent_id,
            "children_ids": children,
            "depth": depth,
            "editor_visibility": obj.GetEditorMode(),
            "render_visibility": obj.GetRenderMode(),
            "selected": bool(obj.GetBit(c4d.BIT_ACTIVE)),
            "enabled": bool(obj.GetDeformMode()),
            "layer": obj.GetLayerObject(doc).GetName() if obj.GetLayerObject(doc) else None,
            "local_matrix": matrix(obj.GetMl()),
            "global_matrix": matrix(obj.GetMg()),
            "position": vector(obj.GetRelPos()),
            "rotation": vector(obj.GetRelRot()),
            "scale": vector(obj.GetRelScale()),
            "bbox_center": vector(obj.GetMp()),
            "bbox_radius": vector(obj.GetRad()),
            "point_count": obj.GetPointCount() if hasattr(obj, "GetPointCount") else None,
            "polygon_count": obj.GetPolygonCount() if hasattr(obj, "GetPolygonCount") else None,
            "tags": [{"name": tag.GetName(), "type_id": tag.GetType(), "type_name": tag.GetTypeName()}
                     for tag in obj.GetTags()],
            "track_count": len(obj.GetCTracks()),
        })
        result.extend(walk(doc, obj.GetDown(), object_id, depth + 1))
        obj = obj.GetNext()
    return result


def snapshot(doc):
    objects = walk(doc, doc.GetFirstObject())
    core = json.dumps(objects, sort_keys=True, separators=(",", ":"))
    return {"objects": objects, "scene_hash": hashlib.sha256(core.encode("utf-8")).hexdigest()}


def diff(before, after):
    old = {item["id"]: item for item in before["objects"]}
    new = {item["id"]: item for item in after["objects"]}
    modified = []
    for object_id in sorted(set(old) & set(new)):
        changes = {}
        for key in ("name", "parent_id", "position", "rotation", "scale", "editor_visibility", "render_visibility", "tags"):
            if old[object_id][key] != new[object_id][key]:
                changes[key] = {"before": old[object_id][key], "after": new[object_id][key]}
        if changes:
            modified.append({"id": object_id, "name": new[object_id]["name"], "changes": changes})
    return {
        "created": [new[key] for key in sorted(set(new) - set(old))],
        "deleted": [old[key] for key in sorted(set(old) - set(new))],
        "modified": modified,
    }


def assertions(doc, rules):
    objects = walk(doc, doc.GetFirstObject())
    by_name = {}
    for item in objects:
        by_name.setdefault(item["name"], []).append(item)
    results = []
    for rule in rules:
        try:
            matches = by_name.get(rule.get("object") or rule.get("name"), [])
            actual = None
            if rule["type"] == "object_exists":
                actual = len(matches)
                passed = actual > 0
            elif rule["type"] == "parent_is":
                parents = {item["id"]: item for item in objects}
                actual = parents.get(matches[0]["parent_id"], {}).get("name") if matches else None
                passed = actual == rule["expected"]
            elif rule["type"] == "position_close":
                actual = matches[0]["position"] if matches else None
                passed = actual is not None and all(abs(a - b) <= rule.get("tolerance", 0.001)
                                                    for a, b in zip(actual, rule["expected"]))
            else:
                raise ValueError("unsupported rule: %s" % rule["type"])
            results.append({"rule": rule["type"], "passed": passed, "expected": rule.get("expected", True), "actual": actual})
        except Exception as exc:
            results.append({"rule": rule.get("type"), "passed": False, "expected": rule.get("expected"), "actual": None, "error": str(exc)})
    return {"passed": all(item["passed"] for item in results), "results": results}


started = time.perf_counter()
warnings = []
temp_doc = c4d.documents.BaseDocument()
try:
    group = c4d.BaseObject(c4d.Onull)
    group.SetName("Verify_Group")
    temp_doc.InsertObject(group)
    before = snapshot(temp_doc)

    cube = c4d.BaseObject(c4d.Ocube)
    cube.SetName("Verify_Cube")
    cube.SetRelPos(c4d.Vector(100, 0, 0))
    temp_doc.InsertObject(cube, group)
    cube.MakeTag(c4d.Tphong)
    after = snapshot(temp_doc)

    rules = [
        {"type": "object_exists", "name": "Verify_Cube"},
        {"type": "parent_is", "object": "Verify_Cube", "expected": "Verify_Group"},
        {"type": "position_close", "object": "Verify_Cube", "expected": [100, 0, 0], "tolerance": 0.01},
        {"type": "unsupported_rule", "object": "Verify_Cube", "expected": True},
    ]
    stable_hash = after["scene_hash"] == snapshot(temp_doc)["scene_hash"]
    guid_available = hasattr(cube, "GetGUID")
    guid_value = str(cube.GetGUID()) if guid_available else None
    clone = cube.GetClone()
    clone_guid = str(clone.GetGUID()) if guid_available else None
    result = {
        "request_id": str(uuid.uuid4()),
        "environment": {
            "c4d_version_raw": c4d.GetC4DVersion(),
            "python_version": __import__("sys").version,
            "frame_scene_available": hasattr(c4d.documents, "FrameScene"),
        },
        "scene_tree": after["objects"],
        "snapshot_hash_stable": stable_hash,
        "diff": diff(before, after),
        "assertions": assertions(temp_doc, rules),
        "identity": {"get_guid_available": guid_available, "original": guid_value, "clone": clone_guid, "clone_is_distinct": guid_value != clone_guid},
    }
    payload = {"ok": True, "test": "structured_verification", "duration_ms": round((time.perf_counter() - started) * 1000, 3), "result": result, "warnings": warnings, "error": None}
except Exception as exc:
    payload = {"ok": False, "test": "structured_verification", "duration_ms": round((time.perf_counter() - started) * 1000, 3), "result": {}, "warnings": warnings, "error": {"type": type(exc).__name__, "message": str(exc)}}
finally:
    c4d.documents.KillDocument(temp_doc)

print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
