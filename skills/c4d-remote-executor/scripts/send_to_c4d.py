import argparse
import json
import socket
import sys
import uuid
from pathlib import Path


HOST = "127.0.0.1"
PORT = 4567
RESPONSE_TIMEOUT = 300


def remove_old_previews(current_path):
    current = Path(current_path).resolve()
    for candidate in current.parent.glob("c4d_remote_preview_*.png"):
        if candidate.resolve() == current:
            continue
        try:
            candidate.unlink()
        except OSError:
            pass


def send_script(path, host=HOST, port=PORT, detailed=False, assertions=None,
                preview=False, preview_renderer="viewport"):
    code = path.read_text(encoding="utf-8")
    code = json.dumps({
        "request_id": str(uuid.uuid4()),
        "code": code,
        "verify": {
            "snapshot": True,
            "detailed": detailed,
            "assertions": assertions or [],
            "preview": preview_renderer if preview else False,
        },
    })

    with socket.create_connection((host, port), timeout=10) as sock:
        sock.settimeout(RESPONSE_TIMEOUT)
        sock.sendall(code.encode("utf-8"))
        sock.shutdown(socket.SHUT_WR)

        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)

    return b"".join(chunks).decode("utf-8", "replace")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Send a Python script to the running Cinema 4D Remote Executor."
    )
    parser.add_argument("script", type=Path, help="Path to a .py script to run in C4D.")
    parser.add_argument("--host", default=HOST, help="Executor host. Defaults to 127.0.0.1.")
    parser.add_argument("--port", type=int, default=PORT, help="Executor port. Defaults to 4567.")
    parser.add_argument("--detailed", action="store_true", help="Include detailed object data in JSON snapshots.")
    parser.add_argument("--assertions", type=Path, help="JSON file containing a rules array for scene assertions.")
    parser.add_argument("--preview", action="store_true", help="Render and inspect a framed scene preview.")
    parser.add_argument(
        "--preview-renderer", choices=("viewport", "standard"), default="viewport",
        help="Renderer used by --preview. Defaults to viewport; use standard only when explicitly required.",
    )
    args = parser.parse_args(argv)

    if args.script.suffix.lower() != ".py":
        parser.error("script must be a .py file")

    if not args.script.is_file():
        parser.error("script does not exist: %s" % args.script)
    assertions = None
    if args.assertions:
        try:
            assertion_payload = json.loads(args.assertions.read_text(encoding="utf-8"))
            assertions = (assertion_payload.get("rules", assertion_payload)
                          if isinstance(assertion_payload, dict) else assertion_payload)
            if not isinstance(assertions, list) or not all(isinstance(rule, dict) for rule in assertions):
                raise ValueError("rules must be an array of objects")
        except (OSError, UnicodeError, ValueError) as exc:
            print("ERROR: invalid assertions file: %s" % exc, file=sys.stderr)
            return 1
    try:
        response = send_script(
            args.script, args.host, args.port, args.detailed, assertions,
            args.preview, args.preview_renderer,
        )
    except OSError as exc:
        print("ERROR: communication with C4D Remote Executor failed: %s" % exc, file=sys.stderr)
        return 1

    if args.preview:
        try:
            payload = json.loads(response)
            preview = payload.get("verification", {}).get("preview")
            if preview and preview.get("path"):
                from image_inspection import inspect_image
                remove_old_previews(preview["path"])
                preview["inspection"] = inspect_image(preview["path"])
                if not preview["inspection"]["valid"]:
                    payload["ok"] = False
                    payload["verification_ok"] = False
            response = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
        except Exception as exc:
            print("ERROR: preview inspection failed: %s" % exc, file=sys.stderr)
            try:
                payload = json.loads(response)
                payload["ok"] = False
                payload["verification_ok"] = False
                payload.setdefault("warnings", []).append("client preview inspection failed: %s" % exc)
                response = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
            except ValueError:
                pass
    print(response, end="" if response.endswith("\n") else "\n")
    try:
        return 0 if json.loads(response).get("ok") else 1
    except ValueError:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
