"""Numbers and flags about a stalled agy start; never keep screen text."""
import math
import re
import sys

IDLE_CAP = 31_536_000
LOGIN = r"\b(sign\s*in|log\s*in|login|authenticate|authentication)\b|https?://\S*(?:auth|login|signin)"
TRUST = r"\bdo you trust\b|\(\s*y\s*/\s*n\s*\)|\byes\s*/\s*no\b"
SETUP_WORDS = r"\b(theme|color|colour|inline|trust|setup)\b"
_LOADING = r"\b(loading|connecting|starting|initializing)\b"
_THEME = r"\b(theme|color|colour)\b"


def is_prompt(line):
    return re.fullmatch(r"\s*>\s*", line) is not None


def screen_marks(lines):
    text = "\n".join(lines).lower()
    return {"prompt": any(is_prompt(line) for line in lines),
            "separator": any(" · " in line for line in lines),
            "loading": re.search(_LOADING, text) is not None,
            "login": re.search(LOGIN, text) is not None,
            "trust": re.search(TRUST, text) is not None,
            "theme": re.search(_THEME, text) is not None,
            "banner": "esc to dismiss" in text}


def user_idle_secs():
    """Seconds since the last keyboard or mouse input (Windows and Mac only)."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Info(ctypes.Structure):
                _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]
            info = Info(ctypes.sizeof(Info), 0)
            if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                return None
            kernel = ctypes.windll.kernel32
            kernel.GetTickCount64.restype = ctypes.c_uint64
            # The input time is 32-bit and wraps; compare modulo 2**32.
            value = ((kernel.GetTickCount64() & 0xFFFFFFFF) - info.time) & 0xFFFFFFFF
            return min(round(value / 1000, 1), IDLE_CAP)
        if sys.platform == "darwin":
            import ctypes
            quartz = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            quartz.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
            quartz.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
            value = quartz.CGEventSourceSecondsSinceLastEventType(0, 0xFFFFFFFF)
            return min(round(value, 1), IDLE_CAP) if math.isfinite(value) and value >= 0 else None
    except Exception:
        pass
    return None


def screen_locked():
    """True when the input desktop is unavailable (Windows only)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        user32 = ctypes.windll.user32
        user32.OpenInputDesktop.restype = ctypes.c_void_p
        desktop = user32.OpenInputDesktop(0, False, 0x0001)
        if not desktop:
            return True
        user32.CloseDesktop(ctypes.c_void_p(desktop))
        return False
    except Exception:
        return None
