import importlib.util
import json


path = r"C:\Users\PURE\AppData\Roaming\Maxon\Maxon Cinema 4D 2024_A5DBFF93\plugins\verification_core.py"
spec = importlib.util.spec_from_file_location("c4d_remote_verification_core", path)
verification_core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verification_core)


snapshot = verification_core.scene_snapshot(detailed=True)
print(json.dumps({
    "ok": True,
    "test": "installed_verification_core",
    "result": {
        "object_count": len(snapshot["objects"]),
        "scene_hash": snapshot["scene_hash"],
    },
}, sort_keys=True))
