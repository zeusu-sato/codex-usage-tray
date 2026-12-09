import json
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from providers import antigravity_quota as quota
from quota_support import agy_session
from quota_support.errors import QuotaError

IDENTITY = {"client_id": "cli-path", "cli_version": "1.5.20", "extension_version": "standalone", "binary_path": "agy", "binary_size": 1, "binary_mtime_ns": 1}
GOOD = {"phase": "usage_screen", "phase_secs": 12.3, "idle_secs": 4.5, "groups": 1, "limits": 2}
PARTIAL = b"\x1b[3;1HModels & Quota\r\nAccount: secret@example.invalid\r\nGEMINI MODELS\r\nWeekly Limit Remaining\r\n[===] 100.00%\r\nQuota available\r\nFive Hour Limit Remaining\r\n"


class Terminal:
    def __init__(self):
        self.pending = b">" + bytes([13, 10, 32]) + b"auto " + bytes([194, 183]) + b" Gemini " + bytes([194, 183]) + b" high"
    def write(self, data):
        if data == b"/usage":
            self.pending = b"\x1b[1;1H\x1b[2K> /usage\r\n/usage  Show models & quota"
        if data == b"\r":
            self.pending = PARTIAL
    def read(self, timeout):
        data, self.pending = self.pending, b""
        if not data:
            time.sleep(min(timeout, 0.01))
        return data
    def alive(self): return True
    def terminate_tree(self): pass
    def close(self): pass


class StallTests(unittest.TestCase):
    def capture(self, terminal, timeout):
        with tempfile.TemporaryDirectory() as folder, patch.object(agy_session, "_spawn_terminal", return_value=terminal), patch("time.sleep", side_effect=lambda n: None):
            with self.assertRaises(QuotaError) as caught:
                agy_session.capture_usage_screen("agy", folder, timeout=timeout)
        return caught.exception

    def test_stall_names_phase_and_counts_without_screen_text(self):
        error = self.capture(Terminal(), 1.5)
        self.assertIn(str(error), ("timeout", "usage_screen_missing"))
        self.assertEqual(error.stall["phase"], "usage_screen")
        self.assertEqual((error.stall["groups"], error.stall["limits"]), (1, 2))
        self.assertTrue(quota.stall_valid(error.stall))
        self.assertNotIn("example", json.dumps(error.stall))

    def test_silent_prompt_stalls_in_first_phase(self):
        class Silent(Terminal):
            def write(self, data): pass
        error = self.capture(Silent(), 0.3)
        self.assertEqual((error.stall["phase"], error.stall["groups"], error.stall["limits"]), ("prompt_wait", 0, 0))

    def test_failures_keep_stall_and_read_old_records(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        old = {"at": now.isoformat(), "error": "timeout", "detail": None}
        with tempfile.TemporaryDirectory() as folder, patch("client_registry.current_identity", return_value=IDENTITY), patch("quota_support.agy_session.capture_usage_screen") as capture:
            path = Path(folder, "quota-state.json")
            path.write_text(json.dumps({"schema_version": 2, "failures": [old]}), encoding="utf-8")
            capture.side_effect = QuotaError("timeout", stall=GOOD)
            quota.quota_command(folder, now + timedelta(minutes=6))
            failures = json.loads(path.read_text(encoding="utf-8"))["failures"]
            self.assertEqual(failures[0], old)
            self.assertEqual(failures[1]["stall"], GOOD)
            self.assertNotIn("example", json.dumps(failures))
            capture.side_effect = QuotaError("timeout", stall=dict(GOOD, phase="screen text"))
            quota.quota_command(folder, now + timedelta(minutes=12))
            self.assertNotIn("stall", json.loads(path.read_text(encoding="utf-8"))["failures"][-1])

    def test_invalid_stall_records_are_dropped(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        bad = [dict(GOOD, phase="a@b.c"), dict(GOOD, phase_secs=-1), dict(GOOD, idle_secs=float("inf")), dict(GOOD, idle_secs=999),
               dict(GOOD, groups=True), dict(GOOD, limits=9), dict(GOOD, extra=1), "text", None]
        for stall in bad:
            self.assertFalse(quota.stall_valid(stall), stall)
        records = [{"at": now.isoformat(), "error": "timeout", "detail": None, "stall": item} for item in bad]
        records.append({"at": now.isoformat(), "error": "process_exit", "detail": None, "stall": GOOD})
        records.append({"at": now.isoformat(), "error": "timeout", "detail": None, "stall": GOOD})
        with tempfile.TemporaryDirectory() as folder, patch("client_registry.current_identity", return_value=IDENTITY), patch("quota_support.agy_session.capture_usage_screen", return_value=[]):
            path = Path(folder, "quota-state.json")
            path.write_text(json.dumps({"schema_version": 2, "failures": records}), encoding="utf-8")
            quota.quota_command(folder, now)
            kept = json.loads(path.read_text(encoding="utf-8"))["failures"]
            self.assertEqual([item.get("stall") for item in kept[:1]], [GOOD])

    def test_deadline_is_fifty_seconds(self):
        self.assertEqual(quota.DEADLINE, 50)
        self.assertEqual(agy_session.capture_usage_screen.__kwdefaults__["timeout"], 50.0)
        root = Path(__file__).resolve().parents[2]
        self.assertIn('provider == "antigravity" ? 90000 : 60000', (root / "windows/form/UsageToggleForm.Backend.cs").read_text(encoding="utf-8"))
        self.assertIn('provider == "antigravity" ? 90 : 60', (root / "macos/Sources/Backend.swift").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
