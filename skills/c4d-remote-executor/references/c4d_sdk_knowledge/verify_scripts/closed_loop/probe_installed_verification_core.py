import importlib.util
import json
import os

import c4d


path = os.path.join(os.path.dirname(c4d.storage.GeGetC4DPath(c4d.C4D_PATH_PREFS)),
                    "plugins", "remote_executor", "verification_core.py")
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
