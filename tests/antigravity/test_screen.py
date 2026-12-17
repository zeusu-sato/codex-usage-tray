import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quota_support.antigravity_screen import parse_screen
from quota_support.errors import QuotaError


SCREEN = """Account: nobody@example.invalid
GEMINI MODELS
Models within this group: Gemini
Weekly Limit Remaining
[████░] 95.97%
Refreshes in 6d 11h 50m
Five Hour Limit Remaining
[████░] 93.40%
Refreshes in 4h 30m
CLAUDE AND GPT MODELS
Weekly Limit Remaining
[█████] 100.00%
Quota available
Five Hour Limit Remaining
[█████] 100.00%
Quota available
""".splitlines()


class ScreenTests(unittest.TestCase):
    def parse(self, lines):
        return parse_screen(lines, b"x" * 32)

    def test_valid_and_private(self):
        result = self.parse(SCREEN)
        self.assertEqual(result["groups"]["gemini"]["weekly"]["refresh_minutes"], 9350)
        self.assertIsNone(result["groups"]["claude_gpt"]["weekly"]["refresh_minutes"])
        self.assertNotIn("nobody@example.invalid", repr(result))
        self.assertEqual(len(result["scope_key"]), 64)

    def test_bad_values_and_duplicates(self):
        for original, replacement in [("95.97%", "101.00%"), ("95.97%", "95,97%"),
                                      ("6d 11h 50m", "6d 30h"), ("6d 11h 50m", "1m 2h")]:
            lines = [line.replace(original, replacement) for line in SCREEN]
            with self.subTest(replacement=replacement), self.assertRaises(QuotaError) as error:
                self.parse(lines)
            self.assertNotIn("nobody@example.invalid", str(error.exception))
        with self.assertRaises(QuotaError):
            self.parse(SCREEN + ["GEMINI MODELS"])
        self.assertNotIn("claude_gpt", self.parse(SCREEN[:-2])["groups"])

    def test_refresh_bounds_and_required_sections(self):
        for value in ("8d", "7d 1m", "24h", "60m", "3h 60m"):
            with self.subTest(value=value), self.assertRaises(QuotaError):
                self.parse([line.replace("6d 11h 50m", value) for line in SCREEN])
        with self.assertRaises(QuotaError):
            self.parse([line.replace("4h 30m", "5h 1m") for line in SCREEN])
        with self.assertRaises(QuotaError):
            self.parse(SCREEN[1:])
        with self.assertRaises(QuotaError):
            self.parse(SCREEN[:7])

    def test_incomplete_claude_group_is_omitted(self):
        self.assertNotIn("claude_gpt", self.parse(SCREEN[:14])["groups"])
        self.assertNotIn("claude_gpt", self.parse(SCREEN[:9])["groups"])


if __name__ == "__main__":
    unittest.main()
