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
OLD = {"phase": "usage_screen", "phase_secs": 12.3, "idle_secs": 4.5, "groups": 1, "limits": 2}
MARKS = {"prompt": True, "separator": False, "loading": False, "login": False, "trust": False, "theme": False, "banner": False}
GOOD = dict(OLD, restarted=True, marks=MARKS, bytes=1234, read_idle_secs=3.2, user_idle_secs=600.5, locked=False, agy_version="1.5.20",
            log={"startup": True, "load_code_assist": False, "fetch_models": False, "last_secs": 1.5})
SEEN = {"header": True, "account": True, "gemini": {"weekly": "pr", "five_hour": ""}, "claude_gpt": {"weekly": None, "five_hour": None}}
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
        self.assertTrue(quota.stall_valid(dict(error.stall, agy_version=None)))
        self.assertEqual(set(error.stall), (set(GOOD) | {"seen"}) - {"agy_version"})
        self.assertNotIn("example", json.dumps(error.stall))
        self.assertEqual(error.stall["seen"], SEEN)

    def test_old_records_without_seen_and_bad_seen(self):
        self.assertTrue(quota.stall_valid(GOOD))
        self.assertTrue(quota.stall_valid(dict(GOOD, seen=SEEN)))
        for seen in (dict(SEEN, header=1), dict(SEEN, email="a@b.c"), {k: v for k, v in SEEN.items() if k != "account"},
                     dict(SEEN, gemini={"weekly": "pr"}), dict(SEEN, gemini={"weekly": "x@y", "five_hour": None}),
                     dict(SEEN, gemini={"weekly": ["p"], "five_hour": None}), dict(SEEN, claude_gpt="pr"), None, "text"):
            self.assertFalse(quota.stall_valid(dict(GOOD, seen=seen)), seen)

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

    def test_old_and_new_formats_and_optional_none_are_accepted(self):
        for stall in (OLD, GOOD, dict(GOOD, read_idle_secs=None, user_idle_secs=None, locked=None, agy_version=None, log=None),
                      dict(GOOD, log=dict(GOOD["log"], last_secs=-5))):
            self.assertTrue(quota.stall_valid(stall), stall)

    def test_agy_version_comes_from_client_identity(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        for version, expected in (("1.5.20", "1.5.20"), ("x@y.z", None)):
            with tempfile.TemporaryDirectory() as folder, patch("client_registry.current_identity", return_value=dict(IDENTITY, cli_version=version)), patch("quota_support.agy_session.capture_usage_screen") as capture:
                capture.side_effect = QuotaError("timeout", stall={k: v for k, v in GOOD.items() if k != "agy_version"})
                quota.quota_command(folder, now)
                stall = json.loads(Path(folder, "quota-state.json").read_text(encoding="utf-8"))["failures"][-1]["stall"]
                self.assertEqual(stall["agy_version"], expected)

    def test_invalid_stall_records_are_dropped(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        bad = [dict(GOOD, phase="a@b.c"), dict(GOOD, phase=["prompt_wait"]), dict(GOOD, phase_secs=-1), dict(GOOD, idle_secs=float("inf")), dict(GOOD, idle_secs=999),
               dict(GOOD, groups=True), dict(GOOD, limits=9), dict(GOOD, extra=1), "text", None,
               {k: v for k, v in GOOD.items() if k != "log"}, dict(OLD, restarted=True),
               dict(GOOD, restarted=1), dict(GOOD, bytes=True), dict(GOOD, bytes=100_000_001), dict(GOOD, bytes=1.5),
               dict(GOOD, marks=dict(MARKS, prompt=1)), dict(GOOD, marks={"prompt": True}), dict(GOOD, marks=dict(MARKS, extra=True)),
               dict(GOOD, read_idle_secs=60.1), dict(GOOD, read_idle_secs=True), dict(GOOD, user_idle_secs=31_536_001),
               dict(GOOD, user_idle_secs=float("nan")), dict(GOOD, user_idle_secs=-1), dict(GOOD, locked=0),
               dict(GOOD, agy_version="a@b.c"), dict(GOOD, agy_version="1.2"), dict(GOOD, agy_version=15),
               dict(GOOD, log={"startup": True}), dict(GOOD, log=dict(GOOD["log"], startup=1)),
               dict(GOOD, log=dict(GOOD["log"], last_secs=81)), dict(GOOD, log=dict(GOOD["log"], last_secs=-6)),
               dict(GOOD, log=dict(GOOD["log"], last_secs=float("inf"))), dict(GOOD, log=dict(GOOD["log"], extra=1))]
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
