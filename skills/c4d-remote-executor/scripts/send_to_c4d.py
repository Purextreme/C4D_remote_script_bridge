import argparse
import json
import socket
import sys
import uuid
from pathlib import Path


HOST = "127.0.0.1"
PORT = 4567


def send_script(path, host=HOST, port=PORT, json_response=False, detailed=False, assertions=None, preview=False):
    code = path.read_text(encoding="utf-8")
    if json_response:
        code = json.dumps({
            "request_id": str(uuid.uuid4()),
            "code": code,
            "verify": {"snapshot": True, "detailed": detailed, "assertions": assertions or [], "preview": preview},
        })

    with socket.create_connection((host, port), timeout=10) as sock:
        sock.settimeout(None)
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
    parser.add_argument("--json", action="store_true", help="Use the structured JSON protocol.")
    parser.add_argument("--detailed", action="store_true", help="Include detailed object data in JSON snapshots.")
    parser.add_argument("--assertions", type=Path, help="JSON file containing a rules array for scene assertions.")
    parser.add_argument("--preview", action="store_true", help="Render and inspect a framed scene preview.")
    args = parser.parse_args(argv)

    if args.script.suffix.lower() != ".py":
        parser.error("script must be a .py file")

    if not args.script.is_file():
        parser.error("script does not exist: %s" % args.script)

    try:
        assertions = None
        if args.assertions:
            assertion_payload = json.loads(args.assertions.read_text(encoding="utf-8"))
            assertions = assertion_payload.get("rules", assertion_payload)
        response = send_script(args.script, args.host, args.port, args.json, args.detailed, assertions, args.preview)
    except OSError as exc:
        print("ERROR: could not connect to C4D Remote Executor: %s" % exc, file=sys.stderr)
        return 1

    if args.json and args.preview:
        try:
            payload = json.loads(response)
            preview = payload.get("verification", {}).get("preview")
            if preview and preview.get("path"):
                from image_inspection import inspect_image
                preview["inspection"] = inspect_image(preview["path"])
                if not preview["inspection"]["valid"]:
                    payload["ok"] = False
                    payload["verification_ok"] = False
            response = json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n"
        except (OSError, ValueError) as exc:
            print("WARNING: preview inspection failed: %s" % exc, file=sys.stderr)
    print(response, end="" if response.endswith("\n") else "\n")
    if args.json:
        try:
            return 0 if json.loads(response).get("ok") else 1
        except ValueError:
            return 1
    return 0 if response.startswith("OK") else 1


if __name__ == "__main__":
    raise SystemExit(main())
