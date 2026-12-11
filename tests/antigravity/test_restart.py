import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quota_support import agy_diagnostics, agy_log, agy_session
from quota_support.errors import QuotaError


class Frozen:
    """Prints a loading line once, then stays silent."""
    pid = 4242

    def __init__(self):
        self.pending = b"Loading models..."
        self.terminated = self.closed = False
    def write(self, data): pass
    def read(self, timeout):
        data, self.pending = self.pending, b""
        if not data:
            time.sleep(min(timeout, 0.01))
        return data
    def alive(self): return True
    def terminate_tree(self): self.terminated = True
    def close(self): self.closed = True


class RestartTests(unittest.TestCase):
    def run_frozen(self, terminals, timeout=1.5):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(agy_session, "_spawn_terminal", side_effect=terminals) as spawn, \
                patch.object(agy_session, "RESTART_STALL_SECS", 0.2), patch.object(agy_session, "RESTART_MIN_REMAINING", 0.5), \
                patch("time.sleep", side_effect=lambda n: None):
            with self.assertRaises(QuotaError) as caught:
                agy_session.capture_usage_screen("agy", folder, timeout=timeout)
        return caught.exception, spawn

    def test_restarts_once_then_times_out(self):
        first, second = Frozen(), Frozen()
        error, spawn = self.run_frozen([first, second, Frozen()])
        self.assertEqual(spawn.call_count, 2)
        self.assertTrue(first.terminated and first.closed and second.terminated and second.closed)
        self.assertEqual(str(error), "timeout")
        stall = error.stall
        self.assertEqual(stall["phase"], "prompt_wait")
        self.assertIs(stall["restarted"], True)
        self.assertEqual(stall["bytes"], len(b"Loading models..."))
        self.assertEqual(stall["marks"], {"prompt": False, "separator": False, "loading": True, "login": False, "trust": False, "theme": False, "banner": False})
        self.assertIsNotNone(stall["read_idle_secs"])

    def test_failed_second_spawn_does_not_close_first_terminal_again(self):
        first = Frozen()
        first.terminated = first.closed = 0
        first.terminate_tree = lambda: setattr(first, "terminated", first.terminated + 1)
        first.close = lambda: setattr(first, "closed", first.closed + 1)
        with tempfile.TemporaryDirectory() as folder,                 patch.object(agy_session, "_spawn_terminal", side_effect=[first, QuotaError("pty_unavailable")]),                 patch.object(agy_session, "RESTART_STALL_SECS", 0.2), patch.object(agy_session, "RESTART_MIN_REMAINING", 0.5),                 patch("time.sleep", side_effect=lambda n: None):
            with self.assertRaises(QuotaError) as caught:
                agy_session.capture_usage_screen("agy", folder, timeout=1.5)
        self.assertEqual(str(caught.exception), "pty_unavailable")
        self.assertEqual((first.terminated, first.closed), (1, 1))

    def test_no_restart_when_little_time_remains(self):
        first = Frozen()
        with patch.object(agy_session, "RESTART_MIN_REMAINING", 100):
            error, spawn = self.run_frozen([first, Frozen()], timeout=0.6)
        self.assertEqual(spawn.call_count, 1)
        self.assertIs(error.stall["restarted"], False)

    def test_marks_and_idle_values_are_plain(self):
        marks = agy_diagnostics.screen_marks([">", " auto · Gemini", "Sign in", "esc to dismiss", "Choose theme", "Loading", "Do you trust this folder? (y/n)"])
        self.assertTrue(all(marks.values()))
        self.assertFalse(any(agy_diagnostics.screen_marks([]).values()))
        for platform in ("linux", "freebsd"):
            with patch.object(agy_diagnostics.sys, "platform", platform):
                self.assertIsNone(agy_diagnostics.user_idle_secs())
                self.assertIsNone(agy_diagnostics.screen_locked())


class LogTests(unittest.TestCase):
    def home(self, files):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name, ".gemini", "antigravity-cli", "log")
        log.mkdir(parents=True)
        for name, content, age in files:
            path = log / name
            path.write_bytes(content)
            import os
            os.utime(path, (time.time() - age, time.time() - age))
        return patch.object(Path, "home", return_value=Path(folder.name))

    def test_flags_without_text(self):
        body = b"user@example.invalid CLI startup completed loadCodeAssist token=secret"
        with self.home([("cli-1.log", body, 0)]):
            result = agy_log.read_log(time.time() - 1)
        self.assertEqual({k: v for k, v in result.items() if k != "last_secs"}, {"startup": True, "load_code_assist": True, "fetch_models": False})
        self.assertIsInstance(result["last_secs"], float)
        self.assertNotIn("example", json.dumps(result))
        self.assertNotIn("secret", json.dumps(result))

    def test_prefers_own_pid_then_newest_and_ignores_old(self):
        files = [("cli-100.log", b"fetchAvailableModels", 1), ("cli-200.log", b"CLI startup completed", 0), ("cli-9.log", b"loadCodeAssist", 100)]
        spawned = time.time() - 5
        with self.home(files):
            own = agy_log.read_log(spawned, 100)
            newest = agy_log.read_log(spawned)
            none = agy_log.read_log(time.time() + 100)
        self.assertTrue(own["fetch_models"] and not own["startup"])
        self.assertTrue(newest["startup"] and not newest["fetch_models"])
        self.assertIsNone(none)

    def test_reads_only_the_last_mebibyte(self):
        with self.home([("cli-1.log", b"CLI startup completed" + b"x" * (1 << 20), 0)]):
            self.assertFalse(agy_log.read_log(time.time() - 5)["startup"])

    def test_missing_folder_is_none(self):
        with tempfile.TemporaryDirectory() as empty, patch.object(Path, "home", return_value=Path(empty)):
            self.assertIsNone(agy_log.read_log(time.time()))


if __name__ == "__main__":
    unittest.main()
