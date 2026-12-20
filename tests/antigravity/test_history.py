import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
import usage_forecast
from providers import antigravity_quota as quota
from providers.antigravity_history import align_history

IDENTITY = {"client_id": "cli-path", "cli_version": "1.5.20", "extension_version": "standalone", "binary_path": "agy", "binary_size": 1, "binary_mtime_ns": 1}
START = datetime(2026, 11, 30, 7, tzinfo=timezone.utc)


def screen(percent, five_minutes, week_minutes=6 * 1440 + 700):
    return ["Account: user@example.invalid", "GEMINI MODELS", "Weekly Limit Remaining", f"[===] {percent:.2f}%",
            f"Refreshes in {week_minutes // 1440}d {week_minutes % 1440 // 60}h {week_minutes % 60}m",
            "Five Hour Limit Remaining", f"[===] {percent:.2f}%", f"Refreshes in {five_minutes // 60}h {five_minutes % 60}m"]


def window(remaining, reset):
    return {"kind": "primary", "duration_mins": 300, "remaining_percent": remaining, "resets_at": reset}


def history(reset, samples):
    return [{"kind": "primary", "duration_mins": 300, "resets_at": reset, "samples": samples}]


class HistoryTests(unittest.TestCase):
    def test_refills_and_moving_resets_still_produce_forecast(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            for step in range(14):
                percent = 80 + (0.1 if step % 2 else 0) - step * 0.3
                capture.return_value = screen(percent, 200 - step * 5 + (step % 3) * 7)
                result = quota.quota_command(folder, START + timedelta(minutes=5 * step))
            self.assertNotEqual(result['forecast']['status'], 'collecting')

    def test_refill_raises_samples_to_current_value(self):
        saved = history(10000, [[100.0, 50.0], [400.0, 49.0]])
        aligned = align_history(saved, [window(49.5, 10300)], 500.0)
        self.assertEqual(aligned, history(10300, [[100.0, 50.0], [400.0, 49.5]]))
        capped = align_history(history(10000, [[100.0, 99.9], [400.0, 99.8]]), [window(100, 10300)], 500.0)
        self.assertEqual(capped[0]["samples"], [[100.0, 100], [400.0, 100]])

    def test_weekly_rounding_oscillation_does_not_predict_shortage(self):
        for hours in (1, 4, 16):
            with self.subTest(hours=hours):
                saved = []
                for step in range(hours * 12 + 1):
                    now = 100000 + step * 300
                    current = {"kind": "primary", "duration_mins": 10080,
                               "remaining_percent": 87 + step % 2,
                               "resets_at": 100000 + 10080 * 60 + (step % 3 - 1) * 60}
                    saved = usage_forecast.record(align_history(saved, [current], now), [current], now)
                result = usage_forecast.assess_one(current, saved[0]["samples"], now, "week")
                self.assertNotEqual(result["status"], "at_risk")
                self.assertNotEqual(result["status"], "collecting")

    def test_refills_preserve_net_spent(self):
        saved = []
        for step, remaining in enumerate((95, 92, 93, 90, 91, 88)):
            now = 100000 + step * 300
            current = {"kind": "primary", "duration_mins": 10080,
                       "remaining_percent": remaining,
                       "resets_at": 100000 + 10080 * 60 + (step % 3 - 1) * 60}
            saved = usage_forecast.record(align_history(saved, [current], now), [current], now)
        samples = saved[0]["samples"]
        self.assertEqual(samples[0][1] - samples[-1][1], 95 - 88)
        self.assertEqual([point[0] for point in samples], [100000 + step * 300 for step in range(6)])

    def test_passed_reset_starts_new_history(self):
        with tempfile.TemporaryDirectory() as folder, patch('client_registry.current_identity', return_value=IDENTITY), patch('quota_support.agy_session.capture_usage_screen') as capture:
            capture.return_value = screen(20, 5)
            quota.quota_command(folder, START)
            quota.quota_command(folder, START + timedelta(minutes=2))
            capture.return_value = screen(100, 300)
            quota.quota_command(folder, START + timedelta(minutes=10))
            state = json.loads(Path(folder, 'quota-state.json').read_text(encoding='utf-8'))
            self.assertEqual([len(row['samples']) for row in state['history'] if row['duration_mins'] == 300], [1])
        saved = history(1000, [[100.0, 20.0]])
        self.assertEqual(align_history(saved, [window(100, 20000)], 1000.0), saved)

    def test_resets_within_margin_are_not_aligned(self):
        saved = history(1000, [[100.0, 20.0]])
        self.assertEqual(align_history(saved, [window(100, 5000)], 880.0), saved)
        self.assertEqual(align_history(saved, [window(100, None)], 100.0), saved)
        self.assertEqual(align_history(saved, [window(100, 5000)], 880.0)[0]["resets_at"], 1000)
        self.assertEqual(align_history(saved, [window(20, 5000)], 879.0)[0]["resets_at"], 5000)


if __name__ == "__main__":
    unittest.main()
