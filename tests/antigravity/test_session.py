import unittest

from quota_support.terminal_screen import _Screen


class ScreenTests(unittest.TestCase):
    def test_overwrite_and_erase(self):
        s = _Screen(10, 3)
        s.feed(b"abcdef\rXY\x1b[K")
        self.assertEqual(s.lines()[0], "XY")

    def test_scroll_and_alt_screen(self):
        s = _Screen(5, 2)
        s.feed(b"one\r\ntwo\r\nthree")
        self.assertEqual(s.lines(), ["two", "three"])
        s.feed(b"\x1b[?1049hother\x1b[?1049l")
        self.assertEqual(s.lines(), ["two", "three"])

    def test_wrap_and_wide_characters(self):
        s = _Screen(4, 3)
        s.feed("ab漢z".encode())
        self.assertEqual(s.lines()[:2], ["ab漢", "z"])

    def test_device_status(self):
        responses = []
        s = _Screen(10, 3, responses.append)
        s.feed(b"\x1b[2;3H\x1b[6n")
        self.assertEqual(responses, [b"\x1b[2;3R"])

    def test_delayed_wrap_and_utf8_chunks(self):
        s = _Screen(4, 3)
        s.feed(b"abcd")
        self.assertEqual(s.lines()[:2], ["abcd", ""])
        for byte in "漢".encode("utf-8"):
            s.feed(bytes([byte]))
        self.assertEqual(s.lines()[:2], ["abcd", "漢"])

    def test_scroll_region_and_restore_cursor(self):
        s = _Screen(8, 4)
        s.feed(b"top\x1b[2;3r\x1b[2;1Hone\r\ntwo\r\nnew")
        self.assertEqual(s.lines()[:3], ["top", "two", "new"])
        s.feed(b"\x1b[?1049hother\x1b[?1049l!")
        self.assertEqual(s.lines()[:3], ["top", "two", "new!"])

class SessionTests(unittest.TestCase):
    def run_session(self, mode, timeout=1.3):
        import tempfile
        import time
        from unittest.mock import patch
        from quota_support import agy_session
        from quota_support.errors import QuotaError

        class Terminal:
            def __init__(self):
                self.writes = []
                self.terminated = self.closed = False
                self.pending = {"ok": b"\x1b[?1049h>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high", "login": b"Please sign in", "setup": b"Choose theme\r\n> Dark\r\n> Light", "setup_one": b"Choose theme\r\n> Dark\r\n  Light\r\n  Auto", "trust": b"Do you trust this folder? Yes/No", "silent": b"", "exit": b"", "banner_trust": " ┃ esc to dismiss\r\nDo you trust this folder? Yes/No".encode(), "banner_words": " ┃ Sign in to try the new theme\r\n ┃ ● Option A\r\n ┃ ● Option B\r\n ┃ ESC TO DISMISS".encode(), "banner_inner_trust": " ┃ Do you trust this folder? (y/n)\r\n ┃ esc to dismiss".encode(), "hint": b"\x1b[?1049h>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high", "ambiguous": b"\x1b[?1049h>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high", "partial": b"\x1b[?1049h>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high"}.get(mode, b"")
                if mode in ("gemini_only", "gemini_incomplete"):
                    self.pending = b"\x1b[?1049h>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high"
            def write(self, data):
                self.writes.append(data)
                if data == b"\x1b" and mode == "banner_words":
                    self.pending = b"\x1b[2J\x1b[H>\r\n auto \xc2\xb7 Gemini \xc2\xb7 high"
                if data == b"/usage":
                    self.pending = {"hint": b"\x1b[1;1H\x1b[2K/usage  Show models & quota\r\n\x1b[2K> /usage\r\n\x1b[2K", "ambiguous": b"\x1b[1;1H\x1b[2K> /usage\r\n\x1b[2K> /usage\r\n/usage  Show models & quota"}.get(mode, b"\x1b[1;1H\x1b[2K> /usage\r\n/usage  Show models & quota")
                if data == b"\r":
                    self.pending = b"\x1b[3;1HModels & Quota\r\nAccount: user@example.invalid\r\nGEMINI MODELS\r\nWeekly Limit Remaining\r\n[===] 100.00%\r\nQuota available\r\nFive Hour Limit Remaining\r\n[===] 100.00%\r\nQuota available\r\nCLAUDE AND GPT MODELS\r\nWeekly Limit Remaining\r\n[===] 100.00%\r\nQuota available\r\nFive Hour Limit Remaining\r\n[===] 100.00%\r\nQuota available"
                    if mode in ("gemini_only", "gemini_incomplete"):
                        self.pending = self.pending.split(b"CLAUDE AND GPT MODELS")[0]
                    if mode == "gemini_incomplete":
                        self.pending = self.pending.rsplit(b"Quota available", 1)[0]
                    if mode == "partial":
                        self.full_screen = self.pending
                        self.pending = b"\x1b[3;1HModels & Quota\r\nAccount: user@example.invalid\r\nGEMINI MODELS\r\nWeekly Limit Remaining\r\n[===] 100.00%\r\nQuota available"
                        self.partial_at = time.monotonic()
                        self.partial_stage = 0
            def read(self, timeout):
                if mode == "partial" and hasattr(self, "partial_at") and time.monotonic() - self.partial_at > 0.65:
                    if self.partial_stage == 0:
                        self.pending = self.full_screen.split(b"CLAUDE AND GPT MODELS")[0]
                        self.partial_stage = 1
                        self.partial_at = time.monotonic()
                    elif self.partial_stage == 1:
                        self.pending = self.full_screen
                        self.partial_stage = 2
                if mode == "exit": raise EOFError
                data, self.pending = self.pending, b""
                if not data: time.sleep(timeout)
                return data
            def alive(self): return True
            def terminate_tree(self): self.terminated = True
            def close(self): self.closed = True
        terminal = Terminal()
        with tempfile.TemporaryDirectory() as folder, patch.object(agy_session, "_spawn_terminal", return_value=terminal), patch("time.sleep", side_effect=lambda n: None):
            try:
                result = agy_session.capture_usage_screen("agy", folder, timeout=timeout)
            except QuotaError as error:
                result = error if mode == "gemini_incomplete" else str(error)
        self.assertTrue(terminal.terminated and terminal.closed)
        return result, terminal.writes

    def test_success(self):
        result, writes = self.run_session("ok", 2)
        self.assertIn("Models & Quota", "\n".join(result))
        self.assertEqual(writes.count(b"/usage"), 1)
        self.assertEqual(writes.count(b"\r"), 1)

    def test_gemini_only_returns_at_deadline(self):
        from quota_support.antigravity_screen import parse_screen
        result, _ = self.run_session("gemini_only", 1.2)
        self.assertNotIn("claude_gpt", parse_screen(result, b"x" * 32)["groups"])

    def test_incomplete_gemini_records_stall(self):
        result, _ = self.run_session("gemini_incomplete", 1.2)
        self.assertEqual(str(result), "usage_screen_missing")
        self.assertEqual(result.stall["phase"], "usage_screen")
        self.assertEqual(result.stall["groups"], 1)

    def test_waits_for_partial_screens(self):
        result, writes = self.run_session("partial", 4)
        self.assertIn("CLAUDE AND GPT MODELS", result)
        self.assertEqual(writes.count(b"\r"), 1)

    def test_no_enter_for_hint_above_prompt_or_ambiguous_prompt(self):
        for mode in ("hint", "ambiguous"):
            with self.subTest(mode=mode):
                result, writes = self.run_session(mode)
                self.assertEqual(result, "usage_screen_missing")
                self.assertNotIn(b"\r", writes)

    def test_banner_words(self):
        result, writes = self.run_session("banner_words", 3)
        self.assertIn("Models & Quota", "\n".join(result))
        self.assertEqual(writes[:3], [b"\x1b", b"/usage", b"\r"])
        self.assertEqual(writes.count(b"/usage"), 1)
        self.assertEqual(writes.count(b"\r"), 1)

    def test_banner_security(self):
        for mode, expected in (("banner_trust", "setup_required"), ("banner_inner_trust", "setup_required")):
            with self.subTest(mode=mode):
                result, writes = self.run_session(mode, 1)
                self.assertEqual(result, expected)
                self.assertEqual(writes, [])

    def test_safe_failures(self):
        for mode, expected in (("login", "not_logged_in"), ("setup", "setup_required"), ("setup_one", "setup_required"), ("trust", "setup_required"), ("silent", "timeout"), ("exit", "process_exit")):
            with self.subTest(mode=mode):
                result, writes = self.run_session(mode, 0.05)
                self.assertEqual(result, expected)
                self.assertEqual(writes, [])
