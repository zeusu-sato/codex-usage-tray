import json
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from providers import antigravity_quota as quota
from quota_support.errors import QuotaError

LINES = ["Account: user@example.invalid", "GEMINI MODELS", "Weekly Limit Remaining", "[===] 95.97%", "Refreshes in 6d 11h 50m", "Five Hour Limit Remaining", "[===] 93.40%", "Refreshes in 2h 20m", "CLAUDE AND GPT MODELS", "Weekly Limit Remaining", "[===] 100.00%", "Quota available", "Five Hour Limit Remaining", "[===] 100.00%", "Quota available"]
IDENTITY = {"client_id": "cli-path", "cli_version": "1.5.20", "extension_version": "standalone", "binary_path": "agy", "binary_size": 1, "binary_mtime_ns": 1}

class QuotaTests(unittest.TestCase):
    def test_budget_and_attempt_are_recorded_before_capture(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            def check(*args, **kwargs):
                self.assertEqual(json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))['attempted_at'], now.isoformat())
                self.assertLessEqual(kwargs['timeout'], 50)
                return LINES
            capture.side_effect = check
            quota.quota_command(folder, now)
            capture.assert_called_once()
            capture.reset_mock()
            quota.quota_command(folder, now + timedelta(minutes=6), started=quota.time.monotonic() - 45)
            capture.assert_not_called()
            state = json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))
            self.assertEqual(state['failures'][-1]['error'], 'timeout')
            self.assertIsNotNone(state['snapshot'])

    def test_unexpected_error_does_not_save_message(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', side_effect=RuntimeError('user@example.invalid')):
            quota.quota_command(folder, now)
            saved = Path(folder, 'quota-state.json').read_text(encoding='utf-8')
            self.assertNotIn('user@example.invalid', saved)
            self.assertEqual(json.loads(saved)['failures'][-1]['error'], 'unexpected')
            self.assertEqual(json.loads(saved)['failures'][-1]['detail'], 'RuntimeError')

    def test_exception_class_validation_and_privacy(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        class PrivateError(Exception):
            pass
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            path = Path(folder, 'quota-state.json')
            for index, (error, detail) in enumerate([(ZeroDivisionError('secret'), 'ZeroDivisionError'), (PrivateError('secret'), None)]):
                capture.side_effect = error
                quota.quota_command(folder, now + timedelta(minutes=6 * index))
                state = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(state['failures'][-1]['detail'], detail)
                self.assertNotIn('secret', path.read_text(encoding='utf-8'))
            state['failures'].extend([{'at': now.isoformat(), 'error': 'unexpected', 'detail': value} for value in ('user@example.invalid', 'x' * 65, '9Invalid')])
            path.write_text(json.dumps(state), encoding='utf-8')
            capture.side_effect = None
            capture.return_value = LINES
            quota.quota_command(folder, now + timedelta(minutes=12))
            self.assertEqual([item['detail'] for item in json.loads(path.read_text(encoding='utf-8'))['failures']], ['ZeroDivisionError', None])

    def test_changed_identity_bypasses_throttle_and_discards_snapshot(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY) as identity, patch('quota_support.agy_session.capture_usage_screen', return_value=LINES) as capture:
            quota.quota_command(folder, now)
            identity.return_value = dict(IDENTITY, binary_mtime_ns=2)
            capture.side_effect = QuotaError('timeout')
            result = quota.quota_command(folder, now + timedelta(seconds=1))
            self.assertEqual(capture.call_count, 2)
            self.assertIsNone(result['remaining_percent'])
            self.assertNotIn('snapshot', json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8')))

    def test_capture_cache_and_private_data(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', return_value=LINES):
            now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
            result = quota.quota_command(folder, now)
            self.assertTrue(result['ok'])
            self.assertEqual(result['remaining_percent'], 93.4)
            self.assertEqual(len(result['detail'].splitlines()), 4)
            self.assertIn('残り 93%', result['detail'])
            self.assertEqual(result['title'], 'Usage 残り 93%')
            self.assertEqual(result['scope'], quota.SCOPE)
            self.assertLessEqual(len(result['tooltip']), 63)
            saved = Path(folder, 'quota-state.json').read_text(encoding='utf-8')
            self.assertNotIn('user@example.invalid', saved)
            self.assertNotIn('GEMINI MODELS', saved)
            with patch('quota_support.agy_session.capture_usage_screen', side_effect=AssertionError):
                self.assertTrue(quota.quota_command(folder, now + timedelta(seconds=1))['ok'])

    def test_estimated_reset_includes_truncated_minute(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', return_value=LINES):
            now = datetime(2026, 11, 30, 7, 0, 42, 500000, tzinfo=timezone.utc)
            result = quota.quota_command(folder, now)
            state = json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))
            reset = state['snapshot']['windows'][0]['resets_at']
            self.assertGreaterEqual(reset, now.timestamp() + 141 * 60)
            self.assertLess(reset, now.timestamp() + 141 * 60 + 1)
            self.assertEqual(result['next_reset_at'], reset)

    def test_error_and_previous_value(self):
        session = types.SimpleNamespace(capture_usage_screen=lambda *a, **kw: LINES)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', side_effect=lambda *a, **kw: session.capture_usage_screen(*a, **kw)):
            now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
            quota.quota_command(folder, now)
            def fail(*args, **kwargs):
                raise QuotaError('not_logged_in')
            session.capture_usage_screen = fail
            result = quota.quota_command(folder, now + timedelta(minutes=6))
            self.assertTrue(result['stale'])
            self.assertIn(quota.REASONS['not_logged_in'], result['note'])
            self.assertEqual(json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))['error'], 'not_logged_in')

    def test_details_and_failure_history(self):
        variants = {
            "account_format": ["Account: fixture secret"] + LINES[1:],
            "duplicate_group": LINES + ["GEMINI MODELS"],
            "duplicate_limit": LINES[:3] + [LINES[2]] + LINES[3:],
            "percent_format": [line.replace("95.97%", "95,97%") for line in LINES],
            "duplicate_refresh": LINES[:5] + [LINES[4]] + LINES[5:],
            "refresh_format": [line.replace("6d 11h 50m", "30s") for line in LINES],
            "refresh_range": [line.replace("2h 20m", "5h 1m") for line in LINES],
            "missing_account": LINES[1:],
            "missing_group": LINES[:1],
            "missing_limit": LINES[:5] + LINES[8:],
            "missing_entry": LINES[:3] + LINES[4:],
        }
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            path = Path(folder, 'quota-state.json')
            for index, (detail, lines) in enumerate(list(variants.items()) * 2):
                capture.return_value = lines
                quota.quota_command(folder, now + timedelta(minutes=6 * index))
                state = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(state['error_detail'], detail)
                self.assertEqual(state['failures'][-1]['detail'], detail)
            self.assertEqual(len(state['failures']), 20)
            self.assertNotIn('fixture secret', path.read_text(encoding='utf-8'))
            failures = state['failures']
            capture.return_value = LINES
            quota.quota_command(folder, now + timedelta(minutes=6 * 22))
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertNotIn('error_detail', state)
            self.assertEqual(state['failures'], failures)
            capture.side_effect = QuotaError('incompatible_screen', detail='fixture secret')
            quota.quota_command(folder, now + timedelta(minutes=6 * 23))
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertNotIn('error_detail', state)
            self.assertIsNone(state['failures'][-1]['detail'])
            self.assertNotIn('fixture secret', path.read_text(encoding='utf-8'))

    def test_available_and_other_expired(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', return_value=LINES):
            now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
            result = quota.quota_command(folder, now)
            self.assertIn('Gemini 5\u6642\u9593\u67a0', result['tooltip'])
            state_path = Path(folder, 'quota-state.json')
            state = json.loads(state_path.read_text(encoding='utf-8'))
            for window in state['snapshot']['windows']:
                window['resets_at'] = None
            for window in state['snapshot']['other_windows']:
                window['resets_at'] = int(now.timestamp()) - 60
            state_path.write_text(json.dumps(state), encoding='utf-8')
            result = quota.response(state, now)
            self.assertTrue(result['ok'])
            self.assertIn('Claude/GPT Weekly: \u6b8b\u308a 100%  \u00b7  \u30ea\u30bb\u30c3\u30c8', result['detail'])
            self.assertLessEqual(len(result['tooltip']), 63)

    def test_failure_codes_and_privacy(self):
        codes = list(quota.REASONS) + ['timeout', 'process_exit', 'pty_unavailable', 'unavailable']
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        for previous in (False, True):
            for code in codes:
                with self.subTest(previous=previous, code=code), tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
                    if previous:
                        capture.return_value = LINES
                        quota.quota_command(folder, now)
                    capture.side_effect = QuotaError(code)
                    result = quota.quota_command(folder, now + timedelta(minutes=6))
                    self.assertTrue(result['stale'])
                    self.assertTrue(result['title'])
                    self.assertTrue(result['note'])
                    self.assertLessEqual(len(result['tooltip']), 63)
                    if code == 'setup_required':
                        self.assertEqual(result['title'], '初期設定が済んでいません')
                        self.assertIn(str(Path(folder) / 'agy-workspace'), result['note'])
                    if code != 'setup_required':
                        self.assertIn(quota.REASONS.get(code, 'Antigravity CLI \u304b\u3089\u6b8b\u91cf\u3092\u8aad\u307f\u53d6\u308c\u307e\u305b\u3093\u3067\u3057\u305f\u3002'), result['note'])
                    data = Path(folder, 'quota-state.json').read_text(encoding='utf-8') + json.dumps(result, ensure_ascii=False)
                    self.assertNotIn('user@example.invalid', data)
                    self.assertNotIn('GEMINI MODELS', data)

    def test_history_scope_jitter_and_invalid_salt(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            capture.return_value = LINES
            quota.quota_command(folder, now)
            capture.return_value = [line.replace('2h 20m', '2h 15m').replace('6d 11h 50m', '6d 11h 45m') for line in LINES]
            quota.quota_command(folder, now + timedelta(minutes=6))
            path = Path(folder, 'quota-state.json')
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(state['history'][0]['samples']), 2)
            capture.return_value = [line.replace('user@example.invalid', 'other@example.invalid') for line in capture.return_value]
            quota.quota_command(folder, now + timedelta(minutes=12))
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(state['history'][0]['samples']), 1)
            state['scope_salt'] = 'invalid'
            path.write_text(json.dumps(state), encoding='utf-8')
            quota.quota_command(folder, now + timedelta(minutes=18))
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(bytes.fromhex(state['scope_salt'])), 32)
            self.assertEqual(len(state['history'][0]['samples']), 1)

    def test_source_change_preserves_history_and_failures(self):
        from client_registry import ClientError
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY) as identity, patch('quota_support.agy_session.capture_usage_screen', return_value=LINES) as capture:
            path = Path(folder, 'quota-state.json')
            quota.quota_command(folder, now)
            initial = json.loads(path.read_text(encoding='utf-8'))
            identity.side_effect = ClientError('unavailable')
            quota.quota_command(folder, now + timedelta(minutes=6))
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['history'], initial['history'])
            identity.side_effect = None
            identity.return_value = dict(IDENTITY, binary_mtime_ns=2)
            capture.side_effect = QuotaError('not_logged_in')
            quota.quota_command(folder, now + timedelta(minutes=12))
            state = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(state['history'], initial['history'])
            self.assertEqual(state['scope_salt'], initial['scope_salt'])
            capture.side_effect = None
            capture.return_value = [line.replace('2h 20m', '2h 2m').replace('6d 11h 50m', '6d 11h 32m') for line in LINES]
            quota.quota_command(folder, now + timedelta(minutes=18))
            self.assertEqual(len(json.loads(path.read_text(encoding='utf-8'))['history'][0]['samples']), 2)
            identity.return_value = dict(IDENTITY, binary_mtime_ns=3)
            capture.return_value = [line.replace('user@example.invalid', 'other@example.invalid') for line in capture.return_value]
            quota.quota_command(folder, now + timedelta(minutes=24))
            self.assertEqual(len(json.loads(path.read_text(encoding='utf-8'))['history'][0]['samples']), 1)

    def test_gemini_only_replaces_previous_other_windows(self):
        now = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen', return_value=LINES) as capture:
            quota.quota_command(folder, now)
            capture.return_value = LINES[:8]
            result = quota.quota_command(folder, now + timedelta(minutes=6))
            state = json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))
            self.assertTrue(result['ok'])
            self.assertEqual(state['snapshot']['other_windows'], [])
            self.assertEqual(len(result['detail'].splitlines()), 2)
            self.assertNotIn('Claude/GPT', result['detail'])
