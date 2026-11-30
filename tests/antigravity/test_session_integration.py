import os
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from quota_support.agy_session import _capture_usage_screen
from quota_support.antigravity_screen import parse_screen
from quota_support.errors import QuotaError

FAKE = str(Path(__file__).with_name('fake_agy.py').resolve())

class RealTerminalTests(unittest.TestCase):
    def run_mode(self, mode, timeout=1.5):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'input'
            started = time.monotonic()
            with patch.dict(os.environ, FAKE_AGY_MODE=mode, FAKE_AGY_LOG=str(log)):
                try:
                    result = _capture_usage_screen([sys.executable, FAKE], folder, timeout=timeout)
                except QuotaError as error:
                    result = str(error)
            self.assertLess(time.monotonic() - started, timeout + 5)
            data = log.read_bytes() if log.exists() else b''
            pid_file = Path(str(log) + '.pid')
            if mode in ('ignore_keys', 'child'):
                self.assertTrue(pid_file.exists())
            pid = int(pid_file.read_text()) if pid_file.exists() else None
            if pid:
                if os.name == 'nt':
                    import ctypes
                    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
                    if h:
                        code = ctypes.c_ulong()
                        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
                        ctypes.windll.kernel32.CloseHandle(h)
                        self.assertNotEqual(code.value, 259)
                else:
                    try:
                        os.kill(pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        self.fail('process remains alive')
            return result, re.sub(rb'\x1b\[\d+;\d+R', b'', data)

    def test_ok(self):
        result, data = self.run_mode('ok', 3)
        parse_screen(result, b'x' * 32)
        self.assertEqual(data.count(b'/usage'), 1)
        self.assertEqual(data.count(b'\r'), 1)
        self.assertEqual(data.replace(b'/usage', b'').replace(b'\r', b'').replace(b'\x1b', b'').replace(b'\x03', b''), b'')
        self.assertIn(b'\x1b', data)
        self.assertIn(b'\x03', data)

    def test_banner(self):
        for mode in ('banner', 'banner_words'):
            with self.subTest(mode=mode):
                result, data = self.run_mode(mode, 4)
                parse_screen(result, b'x' * 32)
                self.assertEqual(data.count(b'/usage'), 1)
                self.assertEqual(data.count(b'\r'), 1)
                self.assertRegex(data, rb'^\x1b{1,3}/usage\r[\x1b\x03]*$')

    def test_banner_stuck_and_trust(self):
        result, data = self.run_mode('banner_stuck', 3)
        self.assertEqual(result, 'timeout')
        self.assertEqual(data, b'\x1b' * 3)
        for mode in ('banner_trust', 'banner_inner_trust'):
            with self.subTest(mode=mode):
                result, data = self.run_mode(mode, 2)
                self.assertEqual(result, 'setup_required')
                self.assertEqual(data, b'')

    def test_initial_failures(self):
        for mode, expected in [('login', 'not_logged_in'), ('setup', 'setup_required'), ('trust', 'setup_required'), ('silent', 'timeout'), ('exit', 'process_exit'), ('ignore_keys', 'timeout'), ('child', 'timeout')]:
            with self.subTest(mode=mode):
                result, data = self.run_mode(mode, 0.8)
                self.assertEqual(result, expected)
                self.assertEqual(data, b'')

    def test_missing_or_ambiguous_suggestion(self):
        for mode in ('no_suggestion', 'other_first'):
            with self.subTest(mode=mode):
                result, data = self.run_mode(mode)
                self.assertEqual(result, 'usage_screen_missing')
                self.assertNotIn(b'\r', data)
