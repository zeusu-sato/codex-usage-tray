"""Antigravity forecast history: keep samples across refills and moving reset times."""
import usage_forecast

RESET_MARGIN_SECONDS = 120


def align_history(history, windows, timestamp):
    """Treat windows whose old and new resets are both still ahead as one period.

    The history key moves to the new reset time. A refill raises each saved sample to at least the current value, preserving
    timestamps and the non-increasing series.
    """
    result = {}
    for (kind, duration, old_reset), samples in usage_forecast.valid_history(history).items():
        reset = old_reset
        matches = [w for w in windows if w["kind"] == kind and w["duration_mins"] == duration]
        if (len(matches) == 1 and old_reset is not None and matches[0]["resets_at"] is not None
                and old_reset > timestamp + RESET_MARGIN_SECONDS
                and matches[0]["resets_at"] > timestamp + RESET_MARGIN_SECONDS):
            reset = matches[0]["resets_at"]
            delta = matches[0]["remaining_percent"] - samples[-1][1] if samples else 0
            if delta > 0:
                samples = [[t, max(value, matches[0]["remaining_percent"])] for t, value in samples]
        entry = {"kind": kind, "duration_mins": duration, "resets_at": reset, "samples": samples}
        other = result.get((kind, duration, reset))
        if other is None or (samples and (not other["samples"] or samples[-1][0] > other["samples"][-1][0])):
            result[(kind, duration, reset)] = entry
    return list(result.values())
