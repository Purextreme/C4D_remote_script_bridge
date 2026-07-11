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
MAX_REQUEST_BYTES = 4 * 1024 * 1024
REQUEST_READ_TIMEOUT = 10

_server = None
_server_thread = None
_execution_lock = threading.Lock()


def execution_globals():
    return {"__name__": "__c4d_remote_executor__", "c4d": c4d, "_result": None}


def load_verification_core():
    path = os.path.join(os.path.dirname(__file__), "verification_core.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("c4d_remote_verification_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


try:
    _verification_core = load_verification_core()
except Exception:
    _verification_core = None
    print("C4D Remote Executor could not load verification_core.py:")
    print(traceback.format_exc())


def load_preview_core():
    path = os.path.join(os.path.dirname(__file__), "preview_core.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("c4d_remote_preview_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


try:
    _preview_core = load_preview_core()
except Exception:
    _preview_core = None
    print("C4D Remote Executor could not load preview_core.py:")
    print(traceback.format_exc())


class RemoteExecutorHandler(socketserver.BaseRequestHandler):
    def handle(self):
        peer_host = self.client_address[0]
        if peer_host not in ("127.0.0.1", "::1"):
            self.request.sendall(b"ERROR: remote connections are not allowed\n")
            return

        chunks = []
        try:
            self.request.settimeout(REQUEST_READ_TIMEOUT)
            total = 0
            while True:
                chunk = self.request.recv(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_REQUEST_BYTES:
                    raise ValueError("request exceeds %d bytes" % MAX_REQUEST_BYTES)
                chunks.append(chunk)
            payload = b"".join(chunks).decode("utf-8")
            with _execution_lock:
                result = execute_payload(payload)
        except socket.timeout:
            result = protocol_error("request read timed out")
        except ValueError as exc:
            result = protocol_error(str(exc))
        except Exception as exc:
            result = error_response("HandlerError", str(exc), traceback.format_exc())
        self.request.sendall(result.encode("utf-8", "replace"))


class LocalThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    address_family = socket.AF_INET


def execute_payload(payload):
    try:
        request = json.loads(payload)
    except ValueError as exc:
        return protocol_error("invalid JSON: %s" % exc)
    if not isinstance(request, dict):
        return protocol_error("request must be a JSON object")
    if "code" not in request:
        return protocol_error("request must contain code")
    return execute_json_request(request)


def protocol_error(message):
    return error_response("ProtocolError", message)


def error_response(error_type, message, traceback_text=None):
    error = {"type": error_type, "message": message, "traceback": traceback_text}
    response = {
        "request_id": None, "ok": False, "execution_ok": False, "verification_ok": False,
        "duration_ms": 0.0, "stdout": "", "stderr": "", "result": None, "error": error,
        "verification_error": None,
        "verification": {"before": None, "after": None, "diff": None, "assertions": None, "preview": None},
        "warnings": [],
    }
    return json.dumps(response, ensure_ascii=False, sort_keys=True) + "\n"


def execute_json_request(request):
    request_id = request.get("request_id") or str(uuid.uuid4())
    started = time.perf_counter()
    stdout = io.StringIO()
    stderr = io.StringIO()
    execution_error = None
    verification_error = None
    before = None
    after = None
    diff = None
    assertions = None
    preview = None
    verify = {}
    rules = []
    detailed = False
    snapshot_requested = False
    namespace = execution_globals()
    try:
        code = request["code"]
        if not isinstance(code, str):
            raise TypeError("request code must be a string")
        verify = request.get("verify") or {}
        if not isinstance(verify, dict):
            raise TypeError("request verify must be an object")
        preview_renderer = verify.get("preview", False)
        if preview_renderer not in (False, "viewport", "standard"):
            raise ValueError("verify preview must be false, 'viewport', or 'standard'")
        rules = verify.get("assertions") or []
        if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
            raise TypeError("verify assertions must be an array of objects")
        snapshot_requested = bool(verify.get("snapshot", True) or rules)
        detailed_rules = {"tag_exists", "material_assigned"}
        detailed = bool(verify.get("detailed", False) or
                        any(rule.get("type") in detailed_rules for rule in rules))
        if _verification_core and snapshot_requested:
            before = _verification_core.scene_snapshot(detailed=detailed)
        c4d.EventAdd()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(code, namespace)
        c4d.EventAdd()
    except Exception as exc:
        execution_error = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
    finally:
        if _verification_core and snapshot_requested:
            try:
                after = _verification_core.scene_snapshot(detailed=detailed)
                if before is not None:
                    diff = _verification_core.scene_diff(before, after)
                if rules:
                    assertions = _verification_core.scene_assert(rules, after)
            except Exception as exc:
                verification_error = {
                    "type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()
                }
        if verify.get("preview") and _preview_core and execution_error is None and verification_error is None:
            try:
                preview_name = "c4d_remote_preview_%s.png" % uuid.uuid4()
                preview = _preview_core.render_preview(
                    os.path.join(tempfile.gettempdir(), preview_name), renderer=preview_renderer
                )
            except Exception as exc:
                verification_error = {
                    "type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()
                }
    warnings = []
    if not _verification_core:
        warnings.append("verification_core.py is not installed")
    if verify.get("preview") and not _preview_core:
        warnings.append("preview_core.py is not installed")
    verification_unavailable = (snapshot_requested and not _verification_core or
                                verify.get("preview") and not _preview_core)
    verification_passed = (verification_error is None and not verification_unavailable and
                           (assertions is None or assertions.get("passed", False)))
    error = execution_error or verification_error
    response = {
        "request_id": request_id,
        "ok": error is None and verification_passed,
        "execution_ok": execution_error is None,
        "verification_ok": verification_passed,
        "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
        "result": namespace.get("_result"),
        "error": error,
        "verification_error": verification_error,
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
