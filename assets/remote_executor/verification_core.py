"""Small, read-only scene verification helpers for C4D 2024+."""

import hashlib
import json

import c4d


def _vector(value):
    return [round(value.x, 6), round(value.y, 6), round(value.z, 6)]


def _matrix(value):
    return [_vector(value.off), _vector(value.v1), _vector(value.v2), _vector(value.v3)]


def _object_id(obj):
    if hasattr(obj, "GetGUID"):
        return str(obj.GetGUID())
    return "session-%x" % id(obj)


def _tag_info(tag):
    result = {
        "name": tag.GetName(),
        "type_id": tag.GetType(),
        "type_name": tag.GetTypeName(),
    }
    if tag.GetType() == c4d.Ttexture:
        material = tag.GetMaterial()
        result["material"] = material.GetName() if material else None
        result["restriction"] = tag[c4d.TEXTURETAG_RESTRICTION]
        result["projection"] = tag[c4d.TEXTURETAG_PROJECTION]
    return result


def _object_info(doc, obj, parent_id, depth, detailed):
    children = []
    child = obj.GetDown()
    while child:
        children.append(_object_id(child))
        child = child.GetNext()
    layer = obj.GetLayerObject(doc)
    result = {
        "id": _object_id(obj),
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
        "layer": layer.GetName() if layer else None,
        "position": _vector(obj.GetRelPos()),
        "rotation": _vector(obj.GetRelRot()),
        "scale": _vector(obj.GetRelScale()),
    }
    if detailed:
        result.update({
            "local_matrix": _matrix(obj.GetMl()),
            "global_matrix": _matrix(obj.GetMg()),
            "bbox_center": _vector(obj.GetMp()),
            "bbox_radius": _vector(obj.GetRad()),
            "point_count": obj.GetPointCount() if hasattr(obj, "GetPointCount") else None,
            "polygon_count": obj.GetPolygonCount() if hasattr(obj, "GetPolygonCount") else None,
            "tags": [_tag_info(tag) for tag in obj.GetTags()],
            "track_count": len(obj.GetCTracks()),
        })
    return result


def scene_snapshot(doc=None, detailed=False):
    doc = doc or c4d.documents.GetActiveDocument()
    objects = []
    first = doc.GetFirstObject()
    stack = [(first, None, 0)] if first else []
    while stack:
        obj, parent_id, depth = stack.pop()
        object_id = _object_id(obj)
        objects.append(_object_info(doc, obj, parent_id, depth, detailed))
        sibling = obj.GetNext()
        child = obj.GetDown()
        if sibling:
            stack.append((sibling, parent_id, depth))
        if child:
            stack.append((child, object_id, depth + 1))
    canonical_objects = [dict((key, value) for key, value in item.items() if key != "selected")
                         for item in objects]
    canonical = json.dumps(canonical_objects, sort_keys=True, separators=(",", ":"))
    return {
        "scene_hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "objects": objects,
    }


def scene_diff(before, after, tolerance=1e-5):
    old = {item["id"]: item for item in before["objects"]}
    new = {item["id"]: item for item in after["objects"]}
    modified = []
    ignored = {"selected"}
    for object_id in sorted(set(old) & set(new)):
        changes = {}
        for key in sorted(set(old[object_id]) | set(new[object_id])):
            if key in ignored:
                continue
            before_value = old[object_id].get(key)
            after_value = new[object_id].get(key)
            if _equal(before_value, after_value, tolerance):
                continue
            changes[key] = {"before": before_value, "after": after_value}
        if changes:
            modified.append({"id": object_id, "name": new[object_id]["name"], "changes": changes})
    return {
        "created": [new[key] for key in sorted(set(new) - set(old))],
        "deleted": [old[key] for key in sorted(set(old) - set(new))],
        "modified": modified,
    }


def _equal(left, right, tolerance):
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(left - right) <= tolerance
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        return all(_equal(a, b, tolerance) for a, b in zip(left, right))
    if isinstance(left, dict) and isinstance(right, dict) and set(left) == set(right):
        return all(_equal(left[key], right[key], tolerance) for key in left)
    return left == right


def scene_assert(rules, snapshot=None):
    snapshot = snapshot or scene_snapshot(detailed=True)
    objects = snapshot["objects"]
    by_id = {item["id"]: item for item in objects}
    by_name = {}
    for item in objects:
        by_name.setdefault(item["name"], []).append(item)

    results = []
    for rule in rules:
        try:
            results.append(_evaluate_rule(rule, objects, by_id, by_name))
        except Exception as exc:
            results.append({
                "rule": rule.get("type"), "passed": False,
                "expected": rule.get("expected"), "actual": None,
                "error": "%s: %s" % (type(exc).__name__, exc),
            })
    return {"passed": all(item["passed"] for item in results), "results": results}


def _resolve(rule, by_name):
    name = rule.get("object") or rule.get("name")
    matches = by_name.get(name, [])
    if len(matches) > 1:
        raise ValueError("ambiguous object name: %s" % name)
    return matches[0] if matches else None


def _evaluate_rule(rule, objects, by_id, by_name):
    kind = rule["type"]
    obj = _resolve(rule, by_name)
    expected = rule.get("expected", True)
    if kind == "object_exists":
        actual = obj is not None
    elif kind == "object_not_exists":
        actual = obj is None
    elif kind == "object_count":
        actual = len(objects)
    elif kind == "name_equals":
        actual = obj["name"] if obj else None
    elif kind == "object_type_is":
        actual = obj["type_name"] if obj else None
    elif kind == "parent_is":
        parent = by_id.get(obj["parent_id"]) if obj else None
        actual = parent["name"] if parent else None
    elif kind == "child_count":
        actual = len(obj["children_ids"]) if obj else None
    elif kind in ("position_close", "rotation_close", "scale_close"):
        key = kind[:-6]
        actual = obj[key] if obj else None
        passed = actual is not None and _equal(actual, expected, rule.get("tolerance", 1e-3))
        return {"rule": kind, "passed": passed, "expected": expected, "actual": actual}
    elif kind == "visibility_is":
        actual = obj[rule.get("channel", "editor_visibility")] if obj else None
    elif kind == "tag_exists":
        actual = [tag["type_name"] for tag in (obj or {}).get("tags", [])]
        passed = expected in actual or any(tag["type_id"] == expected for tag in (obj or {}).get("tags", []))
        return {"rule": kind, "passed": passed, "expected": expected, "actual": actual}
    elif kind == "material_assigned":
        actual = [tag.get("material") for tag in (obj or {}).get("tags", []) if tag.get("material")]
        return {"rule": kind, "passed": expected in actual, "expected": expected, "actual": actual}
    else:
        raise ValueError("unsupported rule: %s" % kind)
    return {"rule": kind, "passed": actual == expected, "expected": expected, "actual": actual}
