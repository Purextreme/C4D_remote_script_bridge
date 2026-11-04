import json
import socket
import threading
import time
import uuid


def send(payload):
    with socket.create_connection(("127.0.0.1", 4567), timeout=5) as sock:
        sock.settimeout(5)
        sock.sendall(payload.encode("utf-8"))
        sock.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            chunks.append(chunk)
    return json.loads(b"".join(chunks).decode("utf-8"))


def request(code):
    return send(json.dumps({
        "request_id": str(uuid.uuid4()),
        "code": code,
        "verify": {"snapshot": False},
    }))


invalid = send("not-json")
request("_namespace_probe = 'must not leak'")
isolated = request("_result = '_namespace_probe' not in globals()")

responses = [None, None]


def worker(index):
    responses[index] = request(
        "import time\nprint('start-%d')\ntime.sleep(0.15)\nprint('end-%d')\n_result = %d" %
        (index, index, index)
    )


started = time.perf_counter()
threads = [threading.Thread(target=worker, args=(index,)) for index in range(2)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
duration = time.perf_counter() - started

assert invalid["ok"] is False and invalid["error"]["type"] == "ProtocolError"
assert isolated["ok"] is True and isolated["result"] is True
assert duration >= 0.28
assert all(response["ok"] for response in responses)
assert responses[0]["stdout"] == "start-0\nend-0\n"
assert responses[1]["stdout"] == "start-1\nend-1\n"
print(json.dumps({
    "ok": True,
    "invalid_protocol_rejected": True,
    "namespace_isolated": True,
    "requests_serialized": True,
    "duration_ms": round(duration * 1000, 3),
}, sort_keys=True))
