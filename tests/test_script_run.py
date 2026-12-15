"""Tests for Apps Script execution response formatting (no network)."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from workspace_operator.handlers.apps_script import (
    format_script_response,
    restore_script_backup_handler,
)


class SuccessTests(unittest.TestCase):
    def test_renders_json_result(self):
        text = format_script_response("doWork", {"result": {"ok": True, "rows": 3}})
        self.assertIn("Executed doWork", text)
        self.assertIn('"ok": true', text)
        self.assertIn('"rows": 3', text)

    def test_no_return_value(self):
        text = format_script_response("doWork", {})
        self.assertIn("(no return value)", text)

    def test_truncates_large_results(self):
        text = format_script_response("doWork", {"result": "x" * 6000})
        self.assertIn("(truncated)", text)
        self.assertLess(len(text), 4200)


class ErrorTests(unittest.TestCase):
    def test_renders_message_and_stack(self):
        response = {
            "error": {
                "message": "ReferenceError: foo is not defined",
                "details": [
                    {
                        "scriptStackTraceElements": [
                            {"function": "doWork", "lineNumber": 12},
                            {"function": "main", "lineNumber": 3},
                        ]
                    }
                ],
            }
        }
        text = format_script_response("doWork", response)
        self.assertTrue(text.startswith("Error: ReferenceError"))
        self.assertIn("at doWork (line 12)", text)
        self.assertIn("at main (line 3)", text)

    def test_error_without_message(self):
        text = format_script_response("doWork", {"error": {}})
        self.assertIn("Apps Script execution failed", text)


class RestoreBackupGuardTests(unittest.TestCase):
    def test_backup_path_must_stay_inside_backup_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside.json"
            outside.write_text("{}", encoding="utf-8")
            config = SimpleNamespace(backup_dir=str(Path(tmp) / "backups"))
            result = restore_script_backup_handler(config, None, str(outside))
            self.assertIn("backup_path must be inside backup_dir", result)

    def test_missing_backup_dir_refuses_arbitrary_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            path.write_text("{}", encoding="utf-8")
            result = restore_script_backup_handler(SimpleNamespace(), None, str(path))
            self.assertIn("backup_dir is not configured", result)


if __name__ == "__main__":
    unittest.main()
