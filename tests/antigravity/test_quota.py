import json
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import antigravity_quota as quota
from quota_support.errors import QuotaError

LINES = ["Account: user@example.invalid", "GEMINI MODELS", "Weekly Limit Remaining", "[===] 95.97%", "Refreshes in 6d 11h 50m", "Five Hour Limit Remaining", "[===] 93.40%", "Refreshes in 2h 20m", "CLAUDE AND GPT MODELS", "Weekly Limit Remaining", "[===] 100.00%", "Quota available", "Five Hour Limit Remaining", "[===] 100.00%", "Quota available"]
IDENTITY = {"client_id": "cli-path", "cli_version": "1.5.20", "extension_version": "standalone", "binary_path": "agy", "binary_size": 1, "binary_mtime_ns": 1}

class QuotaTests(unittest.TestCase):
    def test_capture_cache_and_private_data(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', return_value=LINES):
            now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
            result = quota.quota_command(folder, now)
            self.assertTrue(result['ok'])
            self.assertEqual(result['remaining_percent'], 93.4)
            self.assertEqual(len(result['detail'].splitlines()), 4)
            self.assertEqual(result['scope'], quota.SCOPE)
            self.assertLessEqual(len(result['tooltip']), 63)
            saved = Path(folder, 'quota-state.json').read_text(encoding='utf-8')
            self.assertNotIn('user@example.invalid', saved)
            self.assertNotIn('GEMINI MODELS', saved)
            with patch('quota_support.agy_session.capture_usage_screen', side_effect=AssertionError):
                self.assertTrue(quota.quota_command(folder, now + timedelta(seconds=1))['ok'])

    def test_error_and_previous_value(self):
        session = types.SimpleNamespace(capture_usage_screen=lambda *a: LINES)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', side_effect=lambda *a: session.capture_usage_screen(*a)):
            now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
            quota.quota_command(folder, now)
            def fail(*args):
                raise QuotaError('not_logged_in')
            session.capture_usage_screen = fail
            result = quota.quota_command(folder, now + timedelta(minutes=6))
            self.assertTrue(result['stale'])
            self.assertIn(quota.REASONS['not_logged_in'], result['note'])
            self.assertEqual(json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))['error'], 'not_logged_in')
