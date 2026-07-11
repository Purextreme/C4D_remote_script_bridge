import socket
import socketserver
import threading
import traceback
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import time
import uuid

import c4d


HOST = "127.0.0.1"
PORT = 4567

_server = None
_server_thread = None
_globals = {
    "__name__": "__c4d_remote_executor__",
    "c4d": c4d,
}


def load_verification_core():
    path = os.path.join(os.path.dirname(__file__), "verification_core.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("c4d_remote_verification_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_verification_core = load_verification_core()


def load_preview_core():
    path = os.path.join(os.path.dirname(__file__), "preview_core.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("c4d_remote_preview_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_preview_core = load_preview_core()


class RemoteExecutorHandler(socketserver.BaseRequestHandler):
    def handle(self):
        peer_host = self.client_address[0]
        if peer_host not in ("127.0.0.1", "::1"):
            self.request.sendall(b"ERROR: remote connections are not allowed\n")
            return

        chunks = []
        while True:
            chunk = self.request.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)

        payload = b"".join(chunks).decode("utf-8")
        result = execute_payload(payload)
        self.request.sendall(result.encode("utf-8", "replace"))


class LocalThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    address_family = socket.AF_INET


def execute_code(code):
    stdout = io.StringIO()
    stderr = io.StringIO()
    try:
        c4d.EventAdd()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(code, _globals)
        c4d.EventAdd()
        return "OK\n" + stdout.getvalue() + stderr.getvalue()
    except Exception:
        c4d.EventAdd()
        return "ERROR\n" + stdout.getvalue() + stderr.getvalue() + traceback.format_exc()


def execute_payload(payload):
    if not payload.lstrip().startswith("{"):
        return execute_code(payload)
    try:
        request = json.loads(payload)
    except ValueError:
        return execute_code(payload)
    if not isinstance(request, dict) or "code" not in request:
        return execute_code(payload)
    return execute_json_request(request)


def execute_json_request(request):
    request_id = request.get("request_id") or str(uuid.uuid4())
    started = time.perf_counter()
    stdout = io.StringIO()
    stderr = io.StringIO()
    error = None
    before = None
    after = None
    diff = None
    assertions = None
    preview = None
    verify = request.get("verify") or {}
    rules = verify.get("assertions") or []
    detailed_rules = {"tag_exists", "material_assigned"}
    detailed = bool(verify.get("detailed", False) or
                    any(rule.get("type") in detailed_rules for rule in rules))
    try:
        _globals["_result"] = None
        if _verification_core and verify.get("snapshot", True):
            before = _verification_core.scene_snapshot(detailed=detailed)
        c4d.EventAdd()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(request["code"], _globals)
        c4d.EventAdd()
    except Exception as exc:
        error = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
    finally:
        if _verification_core and verify.get("snapshot", True):
            try:
                after = _verification_core.scene_snapshot(detailed=detailed)
                if before is not None:
                    diff = _verification_core.scene_diff(before, after)
                if rules:
                    assertions = _verification_core.scene_assert(rules, after)
                if verify.get("preview") and _preview_core:
                    preview_path = os.path.join(tempfile.gettempdir(), "c4d_remote_preview_%s.png" % request_id)
                    preview = _preview_core.render_preview(preview_path)
            except Exception as exc:
                if error is None:
                    error = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
    warnings = []
    if not _verification_core:
        warnings.append("verification_core.py is not installed")
    if verify.get("preview") and not _preview_core:
        warnings.append("preview_core.py is not installed")
    verification_passed = assertions is None or assertions.get("passed", False)
    response = {
        "request_id": request_id,
        "ok": error is None and verification_passed,
        "execution_ok": error is None,
        "verification_ok": verification_passed,
        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "result": _globals.get("_result"),
        "error": error,
        "verification": {"before": before, "after": after, "diff": diff, "assertions": assertions, "preview": preview},
        "warnings": warnings,
    }
    return json.dumps(response, ensure_ascii=False, sort_keys=True, default=str) + "\n"


def start_server():
    global _server, _server_thread

    if _server is not None:
        return

    try:
        _server = LocalThreadingTCPServer((HOST, PORT), RemoteExecutorHandler)
    except OSError:
        _server = None
        raise

    _server_thread = threading.Thread(
        target=_server.serve_forever,
        name="C4DRemoteExecutor",
    )
    _server_thread.daemon = True
    _server_thread.start()
    print("C4D Remote Executor listening on %s:%d" % (HOST, PORT))


def stop_server():
    global _server, _server_thread

    if _server is None:
        return

    _server.shutdown()
    _server.server_close()
    _server = None
    _server_thread = None


def PluginMessage(message_id, data):
    if message_id == getattr(c4d, "C4DPL_PROGRAM_STARTED", None):
        try:
            start_server()
        except Exception:
            print("C4D Remote Executor failed to start:")
            print(traceback.format_exc())
    elif message_id == getattr(c4d, "C4DPL_ENDACTIVITY", None):
        stop_server()

    return True


if __name__ == "__main__":
    try:
        start_server()
    except Exception:
        print("C4D Remote Executor failed to start:")
        print(traceback.format_exc())
