import unittest

from quota_support.agy_session import _Screen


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
