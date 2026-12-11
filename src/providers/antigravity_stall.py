"""Validate the stall record: fixed names, booleans and bounded numbers only."""
import math
import re

from quota_support.agy_diagnostics import IDLE_CAP

DEADLINE = 50
STALL_PHASES = {"prompt_wait", "usage_echo", "usage_screen"}
OLD_KEYS = {"phase", "phase_secs", "idle_secs", "groups", "limits"}
NEW_KEYS = OLD_KEYS | {"restarted", "marks", "bytes", "read_idle_secs", "user_idle_secs", "locked", "agy_version", "log"}
MARKS = {"prompt", "separator", "loading", "login", "trust", "theme", "banner"}
LOG_FLAGS = {"startup", "load_code_assist", "fetch_models"}


def _number(value, low, high):
    return type(value) in (int, float) and math.isfinite(value) and low <= value <= high


def _count(value, top):
    return type(value) is int and 0 <= value <= top


def _log_valid(log):
    return (isinstance(log, dict) and set(log) == LOG_FLAGS | {"last_secs"}
            and all(type(log[key]) is bool for key in LOG_FLAGS)
            and _number(log["last_secs"], -5, DEADLINE + 30))


def stall_valid(stall):
    if not isinstance(stall, dict) or set(stall) not in (OLD_KEYS, NEW_KEYS):
        return False
    secs = lambda value: _number(value, 0, DEADLINE + 10)
    if not (isinstance(stall["phase"], str) and stall["phase"] in STALL_PHASES and secs(stall["phase_secs"]) and secs(stall["idle_secs"])
            and _count(stall["groups"], 2) and _count(stall["limits"], 4)):
        return False
    if set(stall) == OLD_KEYS:
        return True
    marks = stall["marks"]
    version = stall["agy_version"]
    return (type(stall["restarted"]) is bool
            and isinstance(marks, dict) and set(marks) == MARKS and all(type(v) is bool for v in marks.values())
            and _count(stall["bytes"], 100_000_000)
            and (stall["read_idle_secs"] is None or secs(stall["read_idle_secs"]))
            and (stall["user_idle_secs"] is None or _number(stall["user_idle_secs"], 0, IDLE_CAP))
            and (stall["locked"] is None or type(stall["locked"]) is bool)
            and (version is None or (isinstance(version, str) and re.fullmatch(r"\d{1,5}\.\d{1,5}\.\d{1,5}", version) is not None))
            and (stall["log"] is None or _log_valid(stall["log"])))
