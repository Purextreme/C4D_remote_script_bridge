import socket
import socketserver
import threading
import traceback
import contextlib
import importlib.util
import io
import json
import os
import queue
import sys
import tempfile
import time
import uuid

import c4d


HOST = "127.0.0.1"
PORT = 4567
MAX_REQUEST_BYTES = 4 * 1024 * 1024
REQUEST_READ_TIMEOUT = 10
REQUEST_EXECUTION_TIMEOUT = 300.0
DISPATCHER_PLUGIN_ID = 1069997
LIFECYCLE_LOG_PATH = os.path.join(os.path.dirname(__file__), "BridgeLifecycle.log")

_server = None
_server_thread = None
_log_lock = threading.Lock()


def lifecycle(event, request_id=None, **fields):
    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()),
        "event": event,
        "request_id": request_id,
    }
    record.update(fields)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True, default=str)
    with _log_lock:
        with open(LIFECYCLE_LOG_PATH, "a", encoding="utf-8") as stream:
            stream.write(line + "\n")
            stream.flush()


def assert_main_thread():
    if not c4d.threading.GeIsMainThread():
        raise RuntimeError("C4D API execution rejected outside the main thread")


class ProtectionError(RuntimeError):
    pass


class DocumentCaptureContext:
    """Owns one temporary document and guarantees restoration on the main thread."""

    def __init__(self, source_document=None, source_object=None, request_id=None):
        self.source_document = source_document
        self.source_object = source_object
        self.request_id = request_id
        self.original_document = None
        self.original_name = None
        self.original_path = None
        self.temp_document = None
        self.clone = None

    def __enter__(self):
        assert_main_thread()
        self.original_document = self.source_document or c4d.documents.GetActiveDocument()
        self.original_name = self.original_document.GetDocumentName()
        self.original_path = self.original_document.GetDocumentPath()
        try:
            lifecycle("Create Temp Document", self.request_id)
            self.temp_document = c4d.documents.BaseDocument()
            lifecycle("Insert Document", self.request_id)
            c4d.documents.InsertBaseDocument(self.temp_document)
            lifecycle("Set Active", self.request_id)
            c4d.documents.SetActiveDocument(self.temp_document)
            if self.source_object is not None:
                self.clone = self.source_object.GetClone()
                if self.clone is None:
                    raise RuntimeError("GetClone returned None")
                self.temp_document.InsertObject(self.clone)
            return self
        except Exception:
            self.__exit__(*sys.exc_info())
            raise

    def capture(self, callback, *args, **kwargs):
        assert_main_thread()
        lifecycle("Capture", self.request_id)
        return callback(*args, **kwargs)

    def __exit__(self, exc_type, exc_value, exc_traceback):
        cleanup_error = None
        try:
            assert_main_thread()
            if self.original_document is not None:
                lifecycle("Restore", self.request_id)
                original = self.original_document
                try:
                    original.GetDocumentName()
                except ReferenceError:
                    original = c4d.documents.GetFirstDocument()
                    while original is not None:
                        if (original.GetDocumentName() == self.original_name and
                                original.GetDocumentPath() == self.original_path):
                            break
                        original = original.GetNext()
                if original is not None:
                    c4d.documents.SetActiveDocument(original)
        except Exception as exc:
            cleanup_error = exc
            lifecycle("Exception", self.request_id, stage="Restore", error=str(exc))
        try:
            if self.temp_document is not None:
                lifecycle("Kill Document", self.request_id)
                c4d.documents.KillDocument(self.temp_document)
        except Exception as exc:
            cleanup_error = cleanup_error or exc
            lifecycle("Exception", self.request_id, stage="Kill Document", error=str(exc))
        finally:
            self.clone = None
            self.temp_document = None
        if exc_type is None and cleanup_error is not None:
            raise cleanup_error
        return False


def execution_globals(request_id=None):
    return {
        "__name__": "__c4d_remote_executor__",
        "c4d": c4d,
        "DocumentCaptureContext": DocumentCaptureContext,
        "_bridge_preview_core": _preview_core,
        "_bridge_request_id": request_id,
        "_result": None,
    }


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


def load_protection_core():
    path = os.path.join(os.path.dirname(__file__), "protection_core.py")
    if not os.path.isfile(path):
        return None
    spec = importlib.util.spec_from_file_location("c4d_remote_protection_core", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


try:
    _protection_core = load_protection_core()
except Exception:
    _protection_core = None
    print("C4D Remote Executor could not load protection_core.py:")
    print(traceback.format_exc())


def diagnostics(worker_thread_id=None):
    return {
        "worker_thread_id": worker_thread_id,
        "dispatcher_thread_id": None,
        "is_main_thread": False,
        "queue_wait_ms": 0.0,
        "execution_ms": 0.0,
        "total_ms": 0.0,
    }


def error_response(error_type, message, traceback_text=None, request_id=None, diag=None):
    error = {"type": error_type, "message": message, "traceback": traceback_text}
    response = {
        "request_id": request_id, "ok": False, "execution_ok": False, "verification_ok": False,
        "duration_ms": 0.0, "stdout": "", "stderr": "", "result": None, "error": error,
        "verification_error": None,
        "verification": {"before": None, "after": None, "diff": None, "assertions": None, "preview": None},
        "protection": None,
        "warnings": [], "diagnostics": diag or diagnostics(),
    }
    return json.dumps(response, ensure_ascii=False, sort_keys=True) + "\n"


def protocol_error(message, request_id=None, diag=None):
    return error_response("ProtocolError", message, request_id=request_id, diag=diag)


class RequestJob:
    def __init__(self, request, worker_thread_id):
        self.request = request
        self.request_id = request.get("request_id") or str(uuid.uuid4())
        self.request["request_id"] = self.request_id
        self.worker_thread_id = worker_thread_id
        self.enqueued_at = time.perf_counter()
        self.done = threading.Event()
        self.result = None
        self.cancelled = False
        self.started = False
        self.lock = threading.Lock()


class MainThreadDispatcher:
    def __init__(self):
        self.jobs = queue.Queue()
        self.accepting = True
        self.state_lock = threading.Lock()

    def submit(self, request, worker_thread_id):
        with self.state_lock:
            if not self.accepting:
                return error_response(
                    "BridgeShutdown", "Bridge is shutting down", request_id=request.get("request_id"),
                    diag=diagnostics(worker_thread_id))
            job = RequestJob(request, worker_thread_id)
            self.jobs.put(job)
        lifecycle("Queue Push", job.request_id, worker_thread_id=worker_thread_id)
        # Maxon explicitly documents SpecialEventAdd as the cross-thread main-loop entry point.
        c4d.SpecialEventAdd(DISPATCHER_PLUGIN_ID)
        try:
            timeout = float(request.get("timeout_seconds", REQUEST_EXECUTION_TIMEOUT))
        except (TypeError, ValueError):
            timeout = REQUEST_EXECUTION_TIMEOUT
        timeout = max(0.1, min(timeout, REQUEST_EXECUTION_TIMEOUT))
        if job.done.wait(timeout):
            lifecycle("Return Result", job.request_id)
            return job.result
        with job.lock:
            job.cancelled = True
            had_started = job.started
        diag = diagnostics(worker_thread_id)
        diag["total_ms"] = round((time.perf_counter() - job.enqueued_at) * 1000, 3)
        lifecycle("Timeout", job.request_id, started=had_started, total_ms=diag["total_ms"])
        return error_response(
            "BridgeTimeout", "request exceeded %.1f seconds" % timeout,
            request_id=job.request_id, diag=diag)

    def execute_next(self):
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                return
            with job.lock:
                if job.cancelled:
                    self.jobs.task_done()
                    continue
                job.started = True
            break

        popped_at = time.perf_counter()
        diag = diagnostics(job.worker_thread_id)
        diag["dispatcher_thread_id"] = threading.get_ident()
        diag["is_main_thread"] = bool(c4d.threading.GeIsMainThread())
        diag["queue_wait_ms"] = round((popped_at - job.enqueued_at) * 1000, 3)
        lifecycle("Queue Pop", job.request_id, **diag)
        lifecycle("Begin Execute", job.request_id)
        try:
            if not diag["is_main_thread"]:
                job.result = error_response(
                    "MainThreadRequired", "dispatcher callback is not on the C4D main thread",
                    request_id=job.request_id, diag=diag)
            else:
                job.result = execute_json_request(job.request, diag)
        except Exception as exc:
            lifecycle("Exception", job.request_id, stage="Dispatcher", error=str(exc))
            job.result = error_response(
                type(exc).__name__, str(exc), traceback.format_exc(), job.request_id, diag)
        finally:
            job.done.set()
            self.jobs.task_done()
            if not self.jobs.empty():
                c4d.SpecialEventAdd(DISPATCHER_PLUGIN_ID)

    def shutdown(self):
        with self.state_lock:
            self.accepting = False
        lifecycle("Shutdown")
        while True:
            try:
                job = self.jobs.get_nowait()
            except queue.Empty:
                break
            job.result = error_response(
                "BridgeShutdown", "Bridge shut down before execution",
                request_id=job.request_id, diag=diagnostics(job.worker_thread_id))
            job.done.set()
            self.jobs.task_done()


_dispatcher = MainThreadDispatcher()


class DispatcherMessage(c4d.plugins.MessageData):
    def CoreMessage(self, message_id, data):
        if message_id == DISPATCHER_PLUGIN_ID:
            _dispatcher.execute_next()
            return True
        return True


class RemoteExecutorHandler(socketserver.BaseRequestHandler):
    def handle(self):
        peer_host = self.client_address[0]
        if peer_host not in ("127.0.0.1", "::1"):
            self.request.sendall(b"ERROR: remote connections are not allowed\n")
            return

        worker_thread_id = threading.get_ident()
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
            result = execute_payload(payload, worker_thread_id)
        except socket.timeout:
            result = protocol_error("request read timed out", diag=diagnostics(worker_thread_id))
        except ValueError as exc:
            result = protocol_error(str(exc), diag=diagnostics(worker_thread_id))
        except Exception as exc:
            result = error_response(
                "HandlerError", str(exc), traceback.format_exc(), diag=diagnostics(worker_thread_id))
        self.request.sendall(result.encode("utf-8", "replace"))


class LocalThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    address_family = socket.AF_INET


def execute_payload(payload, worker_thread_id):
    try:
        request = json.loads(payload)
    except ValueError as exc:
        return protocol_error("invalid JSON: %s" % exc, diag=diagnostics(worker_thread_id))
    if not isinstance(request, dict):
        return protocol_error("request must be a JSON object", diag=diagnostics(worker_thread_id))
    if "code" not in request:
        return protocol_error(
            "request must contain code", request.get("request_id"), diagnostics(worker_thread_id))
    request["request_id"] = request.get("request_id") or str(uuid.uuid4())
    lifecycle("Receive Request", request["request_id"], worker_thread_id=worker_thread_id)
    return _dispatcher.submit(request, worker_thread_id)


def execute_json_request(request, diag):
    assert_main_thread()
    request_id = request["request_id"]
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
    protection = None
    protection_warnings = []
    execution_stage = "Validate"
    namespace = execution_globals(request_id)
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
        preview_width = int(verify.get("preview_width", 1024))
        preview_height = int(verify.get("preview_height", 1024))
        if preview_width < 1 or preview_height < 1:
            raise ValueError("preview dimensions must be positive")
        rules = verify.get("assertions") or []
        if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
            raise TypeError("verify assertions must be an array of objects")
        safety = request.get("safety")
        if safety is None:
            safety = {}
        elif not isinstance(safety, dict):
            raise TypeError("request safety must be an object")
        intent = safety.get("intent", "mutate")
        if intent not in ("read_only", "mutate"):
            raise ValueError("safety intent must be 'read_only' or 'mutate'")
        protect = safety.get("protect", True)
        if not isinstance(protect, bool):
            raise TypeError("safety protect must be a boolean")
        operation_id = safety.get("operation_id") or request_id
        if not isinstance(operation_id, str) or not operation_id.strip():
            raise ValueError("safety operation_id must be a non-empty string")
        backup_root = safety.get("backup_root")
        if backup_root is not None and not isinstance(backup_root, str):
            raise TypeError("safety backup_root must be a string")
        snapshot_requested = bool(verify.get("snapshot", True) or rules)
        detailed_rules = {"tag_exists", "material_assigned"}
        detailed = bool(verify.get("detailed", False) or
                        any(rule.get("type") in detailed_rules for rule in rules))
        if _verification_core and snapshot_requested:
            before = _verification_core.scene_snapshot(detailed=detailed)

        if intent == "read_only":
            protection = {
                "intent": intent, "requested": False, "ok": True,
                "operation_id": operation_id, "backup": None,
            }
        elif not protect:
            protection = {
                "intent": intent, "requested": False, "ok": True,
                "operation_id": operation_id, "backup": None, "bypassed": True,
            }
            protection_warnings.append("mutation protection was explicitly bypassed")
        else:
            execution_stage = "Protection"
            if _protection_core is None:
                raise ProtectionError("protection_core.py is not installed")
            try:
                protection = _protection_core.protect_document(
                    c4d.documents.GetActiveDocument(), operation_id,
                    backup_root=backup_root, request_id=request_id)
            except Exception as exc:
                raise ProtectionError(str(exc))
            protection["intent"] = intent
            protection["requested"] = True

        execution_stage = "Execute"
        c4d.EventAdd()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(code, namespace)
        c4d.EventAdd()
    except Exception as exc:
        execution_error = {
            "type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc(),
        }
        lifecycle("Exception", request_id, stage=execution_stage, error=str(exc))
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
                lifecycle("Capture", request_id, renderer=preview_renderer)
                preview = _preview_core.render_preview(
                    os.path.join(tempfile.gettempdir(), preview_name), width=preview_width,
                    height=preview_height, renderer=preview_renderer)
            except Exception as exc:
                verification_error = {
                    "type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()
                }
    warnings = list(protection_warnings)
    if not _verification_core:
        warnings.append("verification_core.py is not installed")
    if verify.get("preview") and not _preview_core:
        warnings.append("preview_core.py is not installed")
    verification_unavailable = (snapshot_requested and not _verification_core or
                                verify.get("preview") and not _preview_core)
    verification_passed = (verification_error is None and not verification_unavailable and
                           (assertions is None or assertions.get("passed", False)))
    error = execution_error or verification_error
    diag["execution_ms"] = round((time.perf_counter() - started) * 1000, 3)
    diag["total_ms"] = round(diag["queue_wait_ms"] + diag["execution_ms"], 3)
    response = {
        "request_id": request_id,
        "ok": error is None and verification_passed,
        "execution_ok": execution_error is None,
        "verification_ok": verification_passed,
        "duration_ms": diag["execution_ms"],
        "stdout": stdout.getvalue(), "stderr": stderr.getvalue(),
        "result": namespace.get("_result"), "error": error,
        "verification_error": verification_error,
        "verification": {
            "before": before, "after": after, "diff": diff,
            "assertions": assertions, "preview": preview,
        },
        "protection": protection,
        "warnings": warnings, "diagnostics": diag,
    }
    return json.dumps(response, ensure_ascii=False, sort_keys=True, default=str) + "\n"


def start_server():
    global _server, _server_thread
    if _server is not None:
        return
    _server = LocalThreadingTCPServer((HOST, PORT), RemoteExecutorHandler)
    _server_thread = threading.Thread(target=_server.serve_forever, name="C4DRemoteExecutor")
    _server_thread.daemon = True
    _server_thread.start()
    lifecycle("Bridge Started", host=HOST, port=PORT)
    print("C4D Remote Executor v2 listening on %s:%d" % (HOST, PORT))


def stop_server():
    global _server, _server_thread
    if _server is None:
        return
    _dispatcher.shutdown()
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
    registered = c4d.plugins.RegisterMessagePlugin(
        id=DISPATCHER_PLUGIN_ID,
        str="C4D Remote Executor Main Thread Dispatcher",
        info=c4d.PLUGINFLAG_HIDE,
        dat=DispatcherMessage())
    if not registered:
        print("C4D Remote Executor failed to register MainThreadDispatcher")
    try:
        start_server()
    except Exception:
        print("C4D Remote Executor failed to start:")
        print(traceback.format_exc())
