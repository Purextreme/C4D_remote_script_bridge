import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import time
import traceback
import uuid
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_SOURCE = SKILL_ROOT / "assets" / "remote_executor"
VERIFY_SCRIPTS = SKILL_ROOT / "references" / "c4d_sdk_knowledge" / "verify_scripts"
MAX_REQUEST_BYTES = 4 * 1024 * 1024


def json_literal(value):
    return json.dumps(value, ensure_ascii=False)


class ProductSuite:
    def __init__(self, host, port, report_dir, quick=False):
        self.host = host
        self.port = port
        self.quick = quick
        self.run_id = str(uuid.uuid4())
        self.report_dir = Path(report_dir).resolve()
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.results = []
        self.environment = {}
        self.original_fingerprint = None

    def send_bytes(self, payload, timeout=15):
        with socket.create_connection((self.host, self.port), timeout=10) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            sock.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
        return json.loads(b"".join(chunks).decode("utf-8"))

    def send(self, code, verify=None, safety=None, timeout_seconds=None, timeout=30):
        if safety is None:
            safety = {
                "intent": "read_only",
                "protect": False,
                "operation_id": "suite-read-only-%s" % uuid.uuid4().hex,
            }
        request = {
            "request_id": str(uuid.uuid4()),
            "code": code,
            "verify": verify or {"snapshot": False},
        }
        request["safety"] = safety
        if timeout_seconds is not None:
            request["timeout_seconds"] = timeout_seconds
        return self.send_bytes(json.dumps(request, ensure_ascii=False).encode("utf-8"), timeout)

    def require_ok(self, response):
        if not response.get("ok"):
            raise AssertionError(json.dumps({
                "error": response.get("error"),
                "verification_error": response.get("verification_error"),
                "warnings": response.get("warnings"),
            }, ensure_ascii=False, sort_keys=True))
        if not response.get("diagnostics", {}).get("is_main_thread"):
            raise AssertionError("request did not execute on the C4D main thread")
        return response.get("result")

    def case(self, case_id, title, callback):
        started = time.perf_counter()
        try:
            details = callback() or {}
            result = {
                "id": case_id,
                "title": title,
                "status": "passed",
                "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                "details": details,
            }
        except Exception as exc:
            result = {
                "id": case_id,
                "title": title,
                "status": "failed",
                "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                    "traceback": traceback.format_exc(),
                },
            }
        self.results.append(result)
        print("[%s] %s - %s" % (result["status"].upper(), case_id, title))
        return result

    def c4d_environment(self):
        response = self.send(
            """
import c4d
import os
import sys
doc = c4d.documents.GetActiveDocument()
if doc is None or doc.GetFirstObject() is None:
    raise RuntimeError("Open a test document with at least one object before running the suite.")
_result = {
    "c4d_version": c4d.GetC4DVersion(),
    "python_version": sys.version,
    "document_name": doc.GetDocumentName(),
    "document_path": doc.GetDocumentPath(),
    "document_changed": bool(doc.GetChanged()),
    "plugin_dir": os.path.dirname(_bridge_preview_core.__file__) if _bridge_preview_core else None,
}
"""
        )
        self.environment = self.require_ok(response)
        return self.environment

    def fingerprint(self):
        response = self.send(
            """
import c4d
import hashlib
import json

def vector(value):
    return [round(value.x, 8), round(value.y, 8), round(value.z, 8)]

doc = c4d.documents.GetActiveDocument()
objects = []
first = doc.GetFirstObject()
stack = [(first, None)] if first else []
while stack:
    obj, parent_id = stack.pop()
    object_id = str(obj.GetGUID()) if hasattr(obj, "GetGUID") else "session-%x" % id(obj)
    tags = []
    for tag in obj.GetTags():
        material = tag.GetMaterial() if tag.GetType() == c4d.Ttexture else None
        tags.append([tag.GetType(), tag.GetName(), material.GetName() if material else None])
    objects.append([
        object_id, parent_id, obj.GetName(), obj.GetType(), vector(obj.GetRelPos()),
        vector(obj.GetRelRot()), vector(obj.GetRelScale()), obj.GetEditorMode(),
        obj.GetRenderMode(), tags, len(obj.GetCTracks()),
    ])
    sibling = obj.GetNext()
    child = obj.GetDown()
    if sibling:
        stack.append((sibling, parent_id))
    if child:
        stack.append((child, object_id))

materials = [[mat.GetName(), mat.GetType()] for mat in doc.GetMaterials()]
render_data = doc.GetActiveRenderData().GetDataInstance()
camera = doc.GetActiveBaseDraw().GetSceneCamera(doc)
state = {
    "name": doc.GetDocumentName(),
    "path": doc.GetDocumentPath(),
    "changed": bool(doc.GetChanged()),
    "time": doc.GetTime().Get(),
    "selection": [str(obj.GetGUID()) if hasattr(obj, "GetGUID") else obj.GetName()
                  for obj in doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)],
    "camera": str(camera.GetGUID()) if camera and hasattr(camera, "GetGUID") else None,
    "renderer": render_data[c4d.RDATA_RENDERENGINE],
    "xres": render_data[c4d.RDATA_XRES],
    "yres": render_data[c4d.RDATA_YRES],
    "output": render_data[c4d.RDATA_PATH],
    "objects": objects,
    "materials": materials,
}
canonical = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
_result = {
    "hash": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    "changed": state["changed"],
    "object_count": len(objects),
    "material_count": len(materials),
}
"""
        )
        return self.require_ok(response)

    def open_temp_document(self, builder=""):
        temp_name = "__C4D_REMOTE_SUITE_%s__" % uuid.uuid4().hex
        indented_builder = "\n".join("    " + line for line in builder.splitlines())
        code = """
import c4d
original = c4d.documents.GetActiveDocument()
temp = c4d.documents.BaseDocument()
temp.SetDocumentName(%s)
c4d.documents.InsertBaseDocument(temp)
c4d.documents.SetActiveDocument(temp)
try:
%s
    _result = {
        "temp_name": temp.GetDocumentName(),
        "original_id": id(original),
        "original_name": original.GetDocumentName(),
        "original_path": original.GetDocumentPath(),
    }
except Exception:
    c4d.documents.SetActiveDocument(original)
    c4d.documents.KillDocument(temp)
    c4d.EventAdd()
    raise
c4d.EventAdd()
""" % (json_literal(temp_name), indented_builder or "    pass")
        return self.require_ok(self.send(code, safety={
            "intent": "mutate", "protect": False,
            "operation_id": "suite-temp-open-%s" % uuid.uuid4().hex,
        }))

    def close_temp_document(self, info):
        code = """
import c4d
temp_name = %s
original_id = %d
original_name = %s
original_path = %s
target = None
original = None
doc = c4d.documents.GetFirstDocument()
while doc is not None:
    next_doc = doc.GetNext()
    if doc.GetDocumentName() == temp_name:
        target = doc
    if id(doc) == original_id or (
            doc.GetDocumentName() == original_name and doc.GetDocumentPath() == original_path):
        original = doc
    doc = next_doc
if original is not None:
    c4d.documents.SetActiveDocument(original)
if target is not None:
    c4d.documents.KillDocument(target)
c4d.EventAdd()
_result = {"restored": original is not None, "removed": target is not None}
""" % (
            json_literal(info["temp_name"]), info["original_id"],
            json_literal(info["original_name"]), json_literal(info["original_path"]),
        )
        result = self.require_ok(self.send(code, safety={
            "intent": "mutate", "protect": False,
            "operation_id": "suite-temp-close-%s" % uuid.uuid4().hex,
        }))
        if not result["restored"] or not result["removed"]:
            raise AssertionError("temporary document cleanup was incomplete: %r" % result)
        return result

    def test_offline_compile(self):
        compiled = []
        for path in sorted(SKILL_ROOT.rglob("*")):
            if path.is_file() and path.suffix.lower() in (".py", ".pyp"):
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
                compiled.append(str(path.relative_to(SKILL_ROOT)))
        return {"compiled_files": len(compiled)}

    def test_plugin_parity(self):
        installed = Path(self.environment["plugin_dir"]).resolve()
        mismatches = []
        hashes = {}
        for name in (
            "remote_executor.pyp",
            "verification_core.py",
            "preview_core.py",
            "protection_core.py",
        ):
            source_path = PLUGIN_SOURCE / name
            installed_path = installed / name
            source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
            installed_hash = hashlib.sha256(installed_path.read_bytes()).hexdigest()
            hashes[name] = {"source": source_hash, "installed": installed_hash}
            if source_hash != installed_hash:
                mismatches.append(name)
        if mismatches:
            raise AssertionError("installed plugin differs from repository: %s" % mismatches)
        return {"installed_dir": str(installed), "hashes": hashes}

    def test_protocol(self):
        invalid = self.send_bytes(b"not-json")
        if invalid.get("error", {}).get("type") != "ProtocolError":
            raise AssertionError("invalid JSON was not rejected")

        malformed_safety = self.send_bytes(json.dumps({
            "request_id": str(uuid.uuid4()),
            "code": "_result = 'must not execute'",
            "verify": {"snapshot": False},
            "safety": [],
        }).encode("utf-8"))
        if malformed_safety.get("error", {}).get("type") != "TypeError":
            raise AssertionError("non-object safety was not rejected")

        self.require_ok(self.send("_namespace_probe = 'must not leak'"))
        isolated = self.require_ok(self.send("_result = '_namespace_probe' not in globals()"))
        if isolated is not True:
            raise AssertionError("request namespace leaked")

        unicode_response = self.send("print('中文输出')\n_result = {'name': '中文场景'}")
        result = self.require_ok(unicode_response)
        if result["name"] != "中文场景" or unicode_response["stdout"] != "中文输出\n":
            raise AssertionError("Unicode transport was corrupted")

        def concurrent_request(index):
            return self.send(
                "import time\nprint('start-%d')\ntime.sleep(0.15)\nprint('end-%d')\n_result=%d" %
                (index, index, index)
            )

        started = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(concurrent_request, range(2)))
        elapsed = time.perf_counter() - started
        for index, response in enumerate(responses):
            self.require_ok(response)
            if response["stdout"] != "start-%d\nend-%d\n" % (index, index):
                raise AssertionError("stdout was interleaved")
        if elapsed < 0.28:
            raise AssertionError("requests were not serialized")

        oversize = self.send_bytes(b"x" * (MAX_REQUEST_BYTES + 1), timeout=30)
        if oversize.get("error", {}).get("type") != "ProtocolError":
            raise AssertionError("oversized request was not rejected")
        self.require_ok(self.send("_result = 'alive-after-protocol-errors'"))
        return {"concurrent_duration_ms": round(elapsed * 1000, 3)}

    def test_common_operations(self):
        response = self.send(
            r'''
import c4d
import os
import tempfile
import uuid

def require(condition, message):
    if not condition:
        raise AssertionError(message)

def matrix_error(left, right):
    return max(
        (left.off - right.off).GetLength(),
        (left.v1 - right.v1).GetLength(),
        (left.v2 - right.v2).GetLength(),
        (left.v3 - right.v3).GetLength(),
    )

original = c4d.documents.GetActiveDocument()
temp = c4d.documents.BaseDocument()
c4d.documents.InsertBaseDocument(temp)
c4d.documents.SetActiveDocument(temp)
save_path = os.path.join(tempfile.gettempdir(), "c4d_remote_suite_%s.c4d" % uuid.uuid4().hex)
loaded = None
try:
    temp.StartUndo()
    undo_cube = c4d.BaseObject(c4d.Ocube)
    undo_cube.SetName("撤销测试")
    temp.InsertObject(undo_cube)
    temp.AddUndo(c4d.UNDOTYPE_NEWOBJ, undo_cube)
    temp.EndUndo()
    require(temp.SearchObject("撤销测试") is not None, "undo setup failed")
    require(temp.DoUndo(), "DoUndo returned false")
    require(temp.SearchObject("撤销测试") is None, "Undo did not remove the object")

    root = c4d.BaseObject(c4d.Onull)
    root.SetName("测试根组")
    root.SetRelPos(c4d.Vector(10, 20, 30))
    temp.InsertObject(root)

    primitive_types = (c4d.Ocube, c4d.Osphere, c4d.Oplane, c4d.Ocylinder, c4d.Otorus)
    primitives = []
    for index, type_id in enumerate(primitive_types):
        obj = c4d.BaseObject(type_id)
        obj.SetName("测试对象_%d" % index)
        obj.SetRelPos(c4d.Vector(index * 50, index * 10, -index * 5))
        obj.SetRelRot(c4d.Vector(index * 0.01, index * 0.02, index * 0.03))
        obj.SetRelScale(c4d.Vector(1 + index * 0.1, 1, 1))
        temp.InsertObject(obj)
        before_parent = obj.GetMg()
        obj.InsertUnder(root)
        obj.SetMg(before_parent)
        require(matrix_error(obj.GetMg(), before_parent) < 1e-8, "global matrix changed during reparent")
        primitives.append(obj)
    require(len(root.GetChildren()) == len(primitives), "hierarchy child count mismatch")

    material = c4d.BaseMaterial(c4d.Mmaterial)
    material.SetName("测试材质")
    material[c4d.MATERIAL_COLOR_COLOR] = c4d.Vector(0.1, 0.3, 0.8)
    material.SetChannelState(c4d.CHANNEL_COLOR, True)
    shader = c4d.BaseShader(c4d.Xbitmap)
    shader[c4d.BITMAPSHADER_FILENAME] = "C:/测试纹理/颜色.png"
    material.InsertShader(shader)
    material[c4d.MATERIAL_COLOR_SHADER] = shader
    temp.InsertMaterial(material)
    texture_tag = primitives[0].MakeTag(c4d.Ttexture)
    texture_tag.SetMaterial(material)
    phong_tag = primitives[0].MakeTag(c4d.Tphong)
    require(texture_tag.GetMaterial() == material, "material assignment failed")
    require(phong_tag is not None, "Phong tag creation failed")
    bitmap_path = shader[c4d.BITMAPSHADER_FILENAME]
    require(
        bitmap_path.replace("\\", "/") == "C:/测试纹理/颜色.png",
        "bitmap path mismatch: %r" % bitmap_path,
    )

    layer = c4d.documents.LayerObject()
    layer.SetName("测试图层")
    layer.InsertUnder(temp.GetLayerObjectRoot())
    require(root.SetLayerObject(layer), "SetLayerObject returned false")
    require(root.GetLayerObject(temp) == layer, "layer assignment mismatch")

    primitives[1].SetEditorMode(c4d.MODE_OFF)
    primitives[1].SetRenderMode(c4d.MODE_ON)
    require(primitives[1].GetEditorMode() == c4d.MODE_OFF, "editor visibility mismatch")
    require(primitives[1].GetRenderMode() == c4d.MODE_ON, "render visibility mismatch")

    points = [c4d.Vector(-50, 0, -50), c4d.Vector(50, 0, -50),
              c4d.Vector(50, 0, 50), c4d.Vector(-50, 0, 50)]
    spline = c4d.SplineObject(len(points), c4d.SPLINETYPE_BEZIER)
    spline.SetName("测试闭合样条")
    spline.ResizeObject(len(points), 1)
    spline.SetAllPoints(points)
    spline.SetSegment(0, len(points), True)
    spline[c4d.SPLINEOBJECT_CLOSED] = True
    spline.Message(c4d.MSG_UPDATE)
    temp.InsertObject(spline)
    require(spline.IsClosed(), "spline is not closed")
    require(spline.GetPointCount() == 4, "spline point count mismatch")

    camera = c4d.BaseObject(c4d.Ocamera)
    camera.SetName("测试摄像机")
    camera.SetRelPos(c4d.Vector(300, 200, 500))
    temp.InsertObject(camera)
    light = c4d.BaseObject(c4d.Olight)
    light.SetName("测试灯光")
    light[c4d.LIGHT_BRIGHTNESS] = 1.25
    temp.InsertObject(light)
    require(abs(light[c4d.LIGHT_BRIGHTNESS] - 1.25) < 1e-8, "light brightness mismatch")

    animated = c4d.BaseObject(c4d.Onull)
    animated.SetName("测试动画")
    temp.InsertObject(animated)
    desc_id = c4d.DescID(
        c4d.DescLevel(c4d.ID_BASEOBJECT_REL_POSITION, c4d.DTYPE_VECTOR, 0),
        c4d.DescLevel(c4d.VECTOR_X, c4d.DTYPE_REAL, 0),
    )
    track = c4d.CTrack(animated, desc_id)
    animated.InsertTrackSorted(track)
    curve = track.GetCurve()
    for frame, value in ((0, 0.0), (10, 100.0)):
        key = curve.AddKey(c4d.BaseTime(frame, temp.GetFps()))["key"]
        key.SetValue(curve, value)
        key.SetInterpolation(curve, c4d.CINTERPOLATION_LINEAR)
    require(curve.GetKeyCount() == 2, "animation key count mismatch")

    flags = c4d.SAVEDOCUMENTFLAGS_AUTOSAVE | c4d.SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST
    saved = c4d.documents.SaveDocument(temp, save_path, flags, c4d.FORMAT_C4DEXPORT)
    require(saved and os.path.isfile(save_path) and os.path.getsize(save_path) > 0, "SaveDocument failed")
    loaded = c4d.documents.LoadDocument(save_path, c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS, None)
    require(loaded is not None, "LoadDocument failed")
    require(loaded.SearchObject("测试根组") is not None, "saved object was not reloadable")
    require(loaded.SearchMaterial("测试材质") is not None, "saved material was not reloadable")

    _result = {
        "primitive_count": len(primitives),
        "root_child_count": len(root.GetChildren()),
        "material_count": len(temp.GetMaterials()),
        "spline_closed": spline.IsClosed(),
        "animation_keys": curve.GetKeyCount(),
        "saved_bytes": os.path.getsize(save_path),
    }
finally:
    if loaded is not None:
        c4d.documents.KillDocument(loaded)
    c4d.documents.SetActiveDocument(original)
    c4d.documents.KillDocument(temp)
    if os.path.isfile(save_path):
        os.remove(save_path)
    c4d.EventAdd()
''',
            safety={
                "intent": "mutate", "protect": False,
                "operation_id": "suite-common-%s" % uuid.uuid4().hex,
            },
            timeout=60,
        )
        result = self.require_ok(response)
        if result["primitive_count"] != 5 or result["animation_keys"] != 2:
            raise AssertionError("operation result mismatch: %r" % result)
        return result

    def test_structured_verification(self):
        info = self.open_temp_document()
        try:
            rules = [
                {"type": "object_exists", "name": "验证立方体"},
                {"type": "object_type_is", "object": "验证立方体", "expected": "Cube"},
                {"type": "parent_is", "object": "验证立方体", "expected": "验证根组"},
                {"type": "position_close", "object": "验证立方体", "expected": [120, 30, -40], "tolerance": 0.001},
                {"type": "tag_exists", "object": "验证立方体", "expected": c4d_value("Tphong")},
                {"type": "material_assigned", "object": "验证立方体", "expected": "验证材质"},
            ]
            response = self.send(
                """
import c4d
doc = c4d.documents.GetActiveDocument()
root = c4d.BaseObject(c4d.Onull)
root.SetName("验证根组")
doc.InsertObject(root)
cube = c4d.BaseObject(c4d.Ocube)
cube.SetName("验证立方体")
cube.SetRelPos(c4d.Vector(120, 30, -40))
doc.InsertObject(cube, root)
cube.MakeTag(c4d.Tphong)
material = c4d.BaseMaterial(c4d.Mmaterial)
material.SetName("验证材质")
doc.InsertMaterial(material)
tag = cube.MakeTag(c4d.Ttexture)
tag.SetMaterial(material)
_result = {"created": True}
""",
                verify={"snapshot": True, "detailed": True, "assertions": rules},
                safety={
                    "intent": "mutate", "protect": False,
                    "operation_id": "suite-verification-%s" % uuid.uuid4().hex,
                },
            )
            self.require_ok(response)
            verification = response["verification"]
            if not verification["assertions"]["passed"]:
                raise AssertionError("structured assertions failed")
            if len(verification["diff"]["created"]) != 2:
                raise AssertionError("created-object diff mismatch")
            return {
                "created": len(verification["diff"]["created"]),
                "assertions": len(verification["assertions"]["results"]),
            }
        finally:
            self.close_temp_document(info)

    def test_preview(self):
        with tempfile.TemporaryDirectory(prefix="c4d_preview_output_") as directory:
            fixture = Path(directory)
            invalid_parent = fixture / "inherited"
            invalid_parent.write_bytes(b"sentinel")
            info = self.open_temp_document(
                """
cube = c4d.BaseObject(c4d.Ocube)
cube.SetName("Preview_Cube")
cube.SetRelPos(c4d.Vector(-80, 0, 0))
temp.InsertObject(cube)
sphere = c4d.BaseObject(c4d.Osphere)
sphere.SetName("Preview_Sphere")
sphere.SetRelPos(c4d.Vector(100, 40, 0))
temp.InsertObject(sphere)
light = c4d.BaseObject(c4d.Olight)
light.SetRelPos(c4d.Vector(250, 300, 350))
temp.InsertObject(light)

path = %s
settings = temp.GetActiveRenderData().GetDataInstance()
settings[c4d.RDATA_GLOBALSAVE] = True
settings[c4d.RDATA_SAVEIMAGE] = True
settings[c4d.RDATA_FORMAT] = c4d.FILTER_PNG
settings.SetFilename(c4d.RDATA_PATH, path + "/image")
settings[c4d.RDATA_MULTIPASS_SAVEIMAGE] = True
settings.SetFilename(c4d.RDATA_MULTIPASS_FILENAME, path + "/multipass")
""" % json_literal(invalid_parent.as_posix())
            )
            read_settings = """
settings = c4d.documents.GetActiveDocument().GetActiveRenderData().GetDataInstance()
_result = {
    "global_save": bool(settings[c4d.RDATA_GLOBALSAVE]),
    "image_save": bool(settings[c4d.RDATA_SAVEIMAGE]),
    "multipass_save": bool(settings[c4d.RDATA_MULTIPASS_SAVEIMAGE]),
    "image_path": settings[c4d.RDATA_PATH],
    "multipass_path": settings[c4d.RDATA_MULTIPASS_FILENAME],
}
"""
            preview_path = None
            try:
                response = self.send(
                    read_settings,
                    verify={"snapshot": False, "preview": "viewport", "preview_width": 512, "preview_height": 512},
                    timeout=60,
                )
                settings_before = self.require_ok(response)
                preview = response["verification"]["preview"]
                preview_path = Path(preview["path"])
                if self.require_ok(self.send(read_settings)) != settings_before:
                    raise AssertionError("preview changed the scene render settings")
                if list(fixture.iterdir()) != [invalid_parent] or invalid_parent.read_bytes() != b"sentinel":
                    raise AssertionError("preview wrote to an inherited render destination")
                if preview["render_result"] != 0 or not preview_path.is_file() or preview_path.stat().st_size < 100:
                    raise AssertionError("preview render artifact is invalid")
                inspection = None
                try:
                    if str(SKILL_ROOT / "scripts") not in sys.path:
                        sys.path.insert(0, str(SKILL_ROOT / "scripts"))
                    from image_inspection import inspect_image
                    inspection = inspect_image(preview_path)
                    if not inspection["valid"]:
                        raise AssertionError("preview image inspection failed: %r" % inspection)
                except ImportError:
                    inspection = {"skipped": "Pillow is not installed"}
                return {"preview": preview, "inspection": inspection}
            finally:
                self.close_temp_document(info)
                if preview_path and preview_path.is_file():
                    preview_path.unlink()

    def test_cloner_bake(self):
        code = (VERIFY_SCRIPTS / "verify_bridge_v2_cloner_bake.py").read_text(encoding="utf-8")
        result = self.require_ok(self.send(
            code,
            safety={
                "intent": "mutate", "protect": False,
                "operation_id": "suite-cloner-%s" % uuid.uuid4().hex,
            },
            timeout=60,
        ))
        if result["frame_count"] != 3 or result["max_matrix_error"] >= 1e-9:
            raise AssertionError("Cloner bake verification mismatch: %r" % result)
        return result

    def test_snapshot_performance(self):
        code = (VERIFY_SCRIPTS / "closed_loop" / "probe_snapshot_performance.py").read_text(encoding="utf-8")
        response = self.send(
            code,
            safety={
                "intent": "mutate", "protect": False,
                "operation_id": "suite-performance-%s" % uuid.uuid4().hex,
            },
            timeout=120,
        )
        self.require_ok(response)
        stdout_payload = json.loads(response["stdout"])
        results = stdout_payload["result"]
        if [item["objects"] for item in results] != [10, 100, 1000, 5000]:
            raise AssertionError("snapshot performance coverage mismatch")
        return {"measurements": results}

    def test_protection_contract(self):
        backup_root = Path(tempfile.mkdtemp(prefix="c4d_remote_suite_backup_"))
        info = self.open_temp_document(
            """
cube = c4d.BaseObject(c4d.Ocube)
cube.SetName("Protection_Cube")
temp.InsertObject(cube)
camera = c4d.BaseObject(c4d.Ocamera)
camera.SetName("Protection_Camera")
temp.InsertObject(camera)
temp.SetChanged()
"""
        )
        try:
            protected_state = self.require_ok(self.send(
                """
import c4d
doc = c4d.documents.GetActiveDocument()
cube = doc.SearchObject("Protection_Cube")
camera = doc.SearchObject("Protection_Camera")
if cube is None or camera is None:
    raise RuntimeError("protection state fixtures not found")
doc.SetActiveObject(cube, c4d.SELECTION_NEW)
doc.GetActiveBaseDraw().SetSceneCamera(camera)
c4d.EventAdd()
_result = {
    "selected": [obj.GetName() for obj in doc.GetActiveObjects(
        c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER
    )],
    "camera": doc.GetActiveBaseDraw().GetSceneCamera(doc).GetName(),
}
""",
                safety={
                    "intent": "mutate",
                    "protect": False,
                    "operation_id": "suite-protection-state-%s" % uuid.uuid4().hex,
                },
                timeout=120,
            ))
            if protected_state != {
                    "selected": ["Protection_Cube"],
                    "camera": "Protection_Camera"}:
                raise AssertionError("protection state setup mismatch: %r" % protected_state)

            operation_id = "suite-protection-%s" % uuid.uuid4().hex
            response = self.send(
                "_result = {'executed': True}",
                safety={
                    "intent": "mutate",
                    "protect": True,
                    "operation_id": operation_id,
                    "backup_root": str(backup_root),
                },
                timeout=120,
            )
            self.require_ok(response)
            protection = response.get("protection")
            if not protection or not protection.get("ok"):
                raise AssertionError("mutating request did not produce protection metadata")
            if protection.get("operation_id") != operation_id:
                raise AssertionError("operation_id was not preserved")
            backup = protection.get("backup") or {}
            backup_path = Path(backup.get("path", ""))
            if not backup.get("validated") or not backup_path.is_file() or backup_path.stat().st_size == 0:
                raise AssertionError("backup artifact was not validated")
            manifest_path = Path(backup.get("manifest_path", ""))
            if not manifest_path.is_file():
                raise AssertionError("backup manifest was not created")

            recovery = self.require_ok(self.send(
                """
import c4d
path = %s
loaded = c4d.documents.LoadDocument(
    path, c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS, None
)
if loaded is None:
    raise RuntimeError("backup recovery load failed")
try:
    _result = {
        "objects": len(loaded.GetObjects()),
        "materials": len(loaded.GetMaterials()),
    }
finally:
    c4d.documents.KillDocument(loaded)
""" % json_literal(str(backup_path)),
                safety={
                    "intent": "read_only",
                    "protect": False,
                    "operation_id": "suite-recovery-%s" % uuid.uuid4().hex,
                },
                timeout=120,
            ))
            if recovery != {"objects": 2, "materials": 0}:
                raise AssertionError("backup recovery summary mismatch: %r" % recovery)

            reused_response = self.send(
                "_result = {'executed_again': True}",
                safety={
                    "intent": "mutate",
                    "protect": True,
                    "operation_id": operation_id,
                    "backup_root": str(backup_root),
                },
                timeout=120,
            )
            self.require_ok(reused_response)
            reused = reused_response.get("protection") or {}
            if not reused.get("reused") or reused.get("backup", {}).get("path") != str(backup_path):
                raise AssertionError(
                    "operation_id did not reuse the validated backup: %s" %
                    json.dumps(reused, ensure_ascii=False, sort_keys=True)
                )

            source_dir = backup_root / "source"
            source_dir.mkdir()
            source_path = source_dir / "保护测试场景.c4d"
            saved_state = self.require_ok(self.send(
                """
import c4d
doc = c4d.documents.GetActiveDocument()
path = %s
saved = c4d.documents.SaveDocument(
    doc, path, c4d.SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST,
    c4d.FORMAT_C4DEXPORT
)
loaded = c4d.documents.LoadDocument(
    path, c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS, None
)
if not saved or loaded is None:
    raise RuntimeError("could not create saved document test fixture")
c4d.documents.InsertBaseDocument(loaded)
c4d.documents.SetActiveDocument(loaded)
c4d.documents.KillDocument(doc)
c4d.EventAdd()
_result = {
    "saved": bool(saved),
    "name": loaded.GetDocumentName(),
    "path": loaded.GetDocumentPath(),
    "changed": bool(loaded.GetChanged()),
}
""" % json_literal(str(source_path)),
                safety={
                    "intent": "mutate",
                    "protect": False,
                    "operation_id": "suite-save-source-%s" % uuid.uuid4().hex,
                },
                timeout=120,
            ))
            if not saved_state["saved"] or saved_state["changed"]:
                raise AssertionError("saved clean source state mismatch: %r" % saved_state)
            info["temp_name"] = saved_state["name"]

            clean_operation_id = "suite-protection-clean-%s" % uuid.uuid4().hex
            clean_response = self.send(
                "_result = {'clean_executed': True}",
                safety={
                    "intent": "mutate",
                    "protect": True,
                    "operation_id": clean_operation_id,
                    "backup_root": str(backup_root),
                },
                timeout=120,
            )
            self.require_ok(clean_response)
            clean_protection = clean_response.get("protection") or {}
            clean_backup = clean_protection.get("backup") or {}
            clean_manifest_path = Path(clean_backup.get("manifest_path", ""))
            clean_manifest = json.loads(clean_manifest_path.read_text(encoding="utf-8"))
            if clean_manifest.get("document", {}).get("changed") is not False:
                raise AssertionError("clean saved document was not recorded as clean")
            if "保护测试场景" not in Path(clean_backup.get("path", "")).name:
                raise AssertionError(
                    "non-ASCII source name was not preserved: saved=%s backup=%s" %
                    (json.dumps(saved_state, ensure_ascii=False, sort_keys=True),
                     clean_backup.get("path"))
                )

            dirty_state = self.require_ok(self.send(
                """
import c4d
doc = c4d.documents.GetActiveDocument()
cube = doc.SearchObject("Protection_Cube")
if cube is None:
    raise RuntimeError("Protection_Cube not found")
doc.StartUndo()
try:
    doc.AddUndo(c4d.UNDOTYPE_CHANGE, cube)
    cube.SetRelPos(c4d.Vector(25.0, 0.0, 0.0))
finally:
    doc.EndUndo()
doc.SetChanged()
c4d.EventAdd()
_result = {"changed": bool(doc.GetChanged())}
""",
                safety={
                    "intent": "mutate",
                    "protect": False,
                    "operation_id": "suite-dirty-source-%s" % uuid.uuid4().hex,
                },
            ))
            if not dirty_state["changed"]:
                raise AssertionError("saved source did not enter dirty state")

            dirty_operation_id = "suite-protection-dirty-%s" % uuid.uuid4().hex
            dirty_response = self.send(
                "_result = {'dirty_executed': True}",
                safety={
                    "intent": "mutate",
                    "protect": True,
                    "operation_id": dirty_operation_id,
                    "backup_root": str(backup_root),
                },
                timeout=120,
            )
            self.require_ok(dirty_response)
            dirty_protection = dirty_response.get("protection") or {}
            dirty_backup = dirty_protection.get("backup") or {}
            dirty_manifest = json.loads(
                Path(dirty_backup.get("manifest_path", "")).read_text(encoding="utf-8")
            )
            if dirty_manifest.get("document", {}).get("changed") is not True:
                raise AssertionError("dirty saved document was not recorded as dirty")

            read_only_response = self.send(
                "_result = {'read_only': True}",
                safety={
                    "intent": "read_only",
                    "protect": False,
                    "operation_id": "suite-read-only-protection-%s" % uuid.uuid4().hex,
                    "backup_root": str(backup_root),
                },
            )
            self.require_ok(read_only_response)
            read_only_protection = read_only_response.get("protection") or {}
            if read_only_protection.get("requested") is not False:
                raise AssertionError("read-only request unexpectedly created a backup")

            blocker = backup_root / "not-a-directory"
            blocker.write_text("block backup creation", encoding="utf-8")
            failed_response = self.send(
                "import c4d\nobj=c4d.BaseObject(c4d.Ocube)\nobj.SetName('SHOULD_NOT_EXECUTE')\nc4d.documents.GetActiveDocument().InsertObject(obj)",
                safety={
                    "intent": "mutate",
                    "protect": True,
                    "operation_id": "suite-failed-protection-%s" % uuid.uuid4().hex,
                    "backup_root": str(blocker),
                },
                timeout=120,
            )
            if failed_response.get("ok") is not False:
                raise AssertionError("backup failure did not block execution")
            if failed_response.get("error", {}).get("type") != "ProtectionError":
                raise AssertionError("backup failure did not report ProtectionError")
            absence = self.require_ok(self.send(
                "import c4d\n_result = c4d.documents.GetActiveDocument().SearchObject('SHOULD_NOT_EXECUTE') is None"
            ))
            if absence is not True:
                raise AssertionError("user code ran after backup failure")

            return {
                "protection": protection,
                "reused": reused.get("reused"),
                "recovery": recovery,
                "clean_saved_backup": clean_backup,
                "dirty_saved_backup": dirty_backup,
                "non_ascii_source": saved_state["name"],
                "preserved_state": protected_state,
                "read_only_requested": read_only_protection.get("requested"),
                "failure_blocked": True,
            }
        finally:
            self.close_temp_document(info)
            resolved_root = backup_root.resolve()
            if (resolved_root.parent == Path(tempfile.gettempdir()).resolve() and
                    resolved_root.name.startswith("c4d_remote_suite_backup_")):
                shutil.rmtree(resolved_root, ignore_errors=True)

    def test_timeout_recovery(self):
        response = self.send(
            "import time\ntime.sleep(0.25)\n_result = 'completed-after-timeout'",
            timeout_seconds=0.1,
            timeout=5,
        )
        if response.get("error", {}).get("type") != "BridgeTimeout":
            raise AssertionError("started request did not report BridgeTimeout")
        ping = self.send("_result = 'responsive-after-timeout'", timeout=10)
        if self.require_ok(ping) != "responsive-after-timeout":
            raise AssertionError("bridge did not recover after timeout")
        return {"timeout": response.get("diagnostics"), "recovery": ping.get("diagnostics")}

    def test_stress(self):
        sequential_count = 20 if self.quick else 100
        concurrent_workers = 4 if self.quick else 8
        concurrent_per_worker = 5 if self.quick else 20

        for index in range(sequential_count):
            result = self.require_ok(self.send("_result = %d" % index))
            if result != index:
                raise AssertionError("sequential response mismatch at %d" % index)

        def worker(worker_index):
            completed = 0
            for request_index in range(concurrent_per_worker):
                expected = "%d:%d" % (worker_index, request_index)
                result = self.require_ok(self.send("_result = %s" % json_literal(expected)))
                if result != expected:
                    raise AssertionError("concurrent response mismatch: %s" % expected)
                completed += 1
            return completed

        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrent_workers) as executor:
            completed = sum(executor.map(worker, range(concurrent_workers)))
        return {"sequential": sequential_count, "concurrent": completed, "workers": concurrent_workers}

    def test_original_document_unchanged(self):
        after = self.fingerprint()
        if after != self.original_fingerprint:
            raise AssertionError("original document changed: before=%r after=%r" %
                                 (self.original_fingerprint, after))
        return {"before": self.original_fingerprint, "after": after}

    def write_report(self):
        report = {
            "run_id": self.run_id,
            "environment": self.environment,
            "quick": self.quick,
            "summary": {
                "total": len(self.results),
                "passed": sum(item["status"] == "passed" for item in self.results),
                "failed": sum(item["status"] == "failed" for item in self.results),
            },
            "results": self.results,
        }
        path = self.report_dir / ("product-suite-%s.json" % self.run_id)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return path, report

    def run(self):
        self.case("ENV-001", "C4D environment and bridge connectivity", self.c4d_environment)
        if self.results[-1]["status"] == "failed":
            return self.write_report()
        self.original_fingerprint = self.fingerprint()

        self.case("OFF-001", "Compile every Python and PYP source", self.test_offline_compile)
        self.case("DST-001", "Installed plugin matches repository", self.test_plugin_parity)
        self.case("PRO-001", "Protocol, Unicode, isolation, size and serialization", self.test_protocol)
        self.case("C4D-001", "Common object, hierarchy, material, spline, animation and file operations", self.test_common_operations)
        self.case("VER-001", "Structured snapshots, diffs and assertions", self.test_structured_verification)
        self.case("VIS-001", "Viewport preview and image validation", self.test_preview)
        self.case("MOG-001", "MoGraph Cloner-to-PSR regression", self.test_cloner_bake)
        self.case("PERF-001", "Snapshot performance at 10 to 5000 objects", self.test_snapshot_performance)
        self.case("SAFE-001", "Automatic pre-mutation backup contract", self.test_protection_contract)
        self.case("TIME-001", "Timeout unknown state and recovery", self.test_timeout_recovery)
        self.case("SOAK-001", "Sequential and concurrent request stability", self.test_stress)
        self.case("STATE-001", "Original document remains byte-state equivalent", self.test_original_document_unchanged)
        return self.write_report()


def c4d_value(name):
    values = {
        "Tphong": 5612,
    }
    return values[name]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run the C4D Remote Executor product suite.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=4567)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument(
        "--report-dir",
        default=str(Path(tempfile.gettempdir()) / "C4DRemoteExecutorTests"),
    )
    return parser.parse_args(argv)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = parse_args(argv)
    suite = ProductSuite(args.host, args.port, args.report_dir, args.quick)
    path, report = suite.run()
    print(json.dumps({"report": str(path), "summary": report["summary"]}, ensure_ascii=False))
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
