import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
CLIENT_PATH = SCRIPTS_DIR / "send_to_c4d.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

SPEC = importlib.util.spec_from_file_location("c4d_remote_test_client", CLIENT_PATH)
CLIENT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLIENT)


class SendToC4DClientTests(unittest.TestCase):
    def _script(self, directory):
        path = Path(directory) / "probe.py"
        path.write_text("_result = True\n", encoding="utf-8")
        return path

    def test_mutating_request_defaults_to_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            request = CLIENT.build_request(self._script(directory))

        self.assertEqual(request["safety"]["intent"], "mutate")
        self.assertTrue(request["safety"]["protect"])
        self.assertTrue(request["safety"]["operation_id"])
        self.assertTrue(request["verify"]["snapshot"])

    def test_read_only_request_can_disable_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            request = CLIENT.build_request(
                self._script(directory), intent="read_only", snapshot=False
            )

        self.assertEqual(request["safety"]["intent"], "read_only")
        self.assertFalse(request["verify"]["snapshot"])

    def test_cli_exposes_safety_controls(self):
        response = json.dumps({"ok": True, "verification": {"preview": None}})
        with tempfile.TemporaryDirectory() as directory:
            script = self._script(directory)
            with mock.patch.object(CLIENT, "send_script", return_value=response) as sender:
                result = CLIENT.main([
                    "--read-only",
                    "--no-snapshot",
                    "--operation-id",
                    "unit-operation",
                    str(script),
                ])

        self.assertEqual(result, 0)
        call = sender.call_args
        self.assertEqual(call.kwargs["intent"], "read_only")
        self.assertFalse(call.kwargs["snapshot"])
        self.assertEqual(call.kwargs["operation_id"], "unit-operation")

    def test_unicode_response_prints_under_legacy_windows_stdout(self):
        response = json.dumps(
            {"ok": True, "result": {"name": "中文场景"}, "verification": {"preview": None}},
            ensure_ascii=False,
        )
        buffer = io.BytesIO()
        legacy_stdout = io.TextIOWrapper(buffer, encoding="cp1252", errors="strict")

        with tempfile.TemporaryDirectory() as directory:
            script = self._script(directory)
            with mock.patch.object(CLIENT, "send_script", return_value=response):
                with mock.patch.object(sys, "stdout", legacy_stdout):
                    result = CLIENT.main(["--read-only", "--no-snapshot", str(script)])

        legacy_stdout.flush()
        self.assertEqual(result, 0)
        self.assertIn("中文场景".encode("utf-8"), buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
