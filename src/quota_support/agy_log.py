"""Summarize agy's own log as flags and a number; never return log text."""
import re
import time
from pathlib import Path

_TAIL = 1 << 20


def read_log(spawned_at, pid=None):
    """Flags from the log of the agy started at spawned_at (time.time()), or None."""
    try:
        folder = Path.home() / ".gemini" / "antigravity-cli" / "log"
        found = []
        for path in folder.glob("cli-*.log"):
            mtime = path.stat().st_mtime
            if mtime >= spawned_at - 2:
                own = pid is not None and re.search(rf"(?<!\d){int(pid)}(?!\d)", path.name) is not None
                found.append((own, mtime, path))
        if not found:
            return None
        _, mtime, path = max(found, key=lambda item: item[:2])
        with open(path, "rb") as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - _TAIL))
            data = stream.read(_TAIL)
        return {"startup": b"CLI startup completed" in data,
                "load_code_assist": b"loadCodeAssist" in data,
                "fetch_models": b"fetchAvailableModels" in data,
                "last_secs": round(mtime - spawned_at, 1)}
    except Exception:
        return None
