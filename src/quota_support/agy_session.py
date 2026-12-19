"""Drive agy in a hidden terminal and read its /usage screen."""
import re

from quota_support import agy_diagnostics as diagnostics
from quota_support.agy_log import read_log
from quota_support.antigravity_screen import _GROUPS, _LIMITS
from quota_support.terminal_screen import _Screen


def _spawn_terminal(argv, cwd, env, cols, rows):
    import os
    if os.name == "nt":
        from quota_support.conpty import ConPtyProcess
        return ConPtyProcess.spawn(argv, cwd, env, cols, rows)
    from quota_support.posix_pty import PosixPtyProcess
    return PosixPtyProcess.spawn(argv, cwd, env, cols, rows)


RESTART_STALL_SECS = 15
RESTART_MIN_REMAINING = 10
PHASES = ("prompt_wait", "usage_echo", "usage_screen")


def _scan_groups(lines):
    groups = {}
    group = limit = None
    for raw in lines:
        line = raw.strip()
        if line in _GROUPS:
            group = _GROUPS[line]
            groups.setdefault(group, {})
            limit = None
        elif line in _LIMITS and group:
            limit = _LIMITS[line]
            groups[group].setdefault(limit, set())
        elif group and limit:
            if line.startswith("["):
                groups[group][limit].add("percent")
            elif line.startswith("Refreshes in") or line == "Quota available":
                groups[group][limit].add("refresh")
    return groups


def _seen(lines, groups):
    """Which parts of the usage screen are visible, as fixed names and flags."""
    text = "\n".join(lines)
    seen = {"header": "Models & Quota" in text,
            "account": any(line.strip().startswith("Account:") for line in lines)}
    for name in _GROUPS.values():
        seen[name] = {limit: ("".join(c for c, part in (("p", "percent"), ("r", "refresh")) if part in groups[name][limit])
                              if limit in groups.get(name, {}) else None)
                      for limit in _LIMITS.values()}
    return seen


def _shutdown(terminal, send=None):
    """Stop agy politely when asked, then always kill its descendants."""
    try:
        if send is not None and terminal.alive():
            import time
            for data in (b"\x1b", b"\x03", b"\x03"):
                try:
                    send(data)
                except (OSError, EOFError):
                    break
                time.sleep(0.3)
            end = time.monotonic() + 2
            while terminal.alive() and time.monotonic() < end:
                time.sleep(0.05)
    finally:
        try:
            terminal.terminate_tree()
        finally:
            terminal.close()


def capture_usage_screen(binary: str, workspace: str, *, timeout: float = 50.0) -> list[str]:
    return _capture_usage_screen([binary], workspace, timeout=timeout)


def _capture_usage_screen(argv, workspace, *, timeout=50.0):
    import os
    import time
    from external_process import environment
    from quota_support.errors import QuotaError

    deadline = time.monotonic() + max(0, timeout)
    os.makedirs(workspace, exist_ok=True)
    env = environment()
    env.update(AGY_CLI_DISABLE_AUTO_UPDATE="1", TERM="xterm-256color")
    sent = set()
    phase = 1
    phase_at = time.monotonic()
    banner_escapes = 0
    restarted = False
    terminal = screen = last = None
    changed = last_read = spawned_at = 0
    received = 0

    def send(data):
        if data not in (b"/usage", b"\r", b"\x1b", b"\x03", b"\x04") and not re.fullmatch(rb"\x1b\[\d+;\d+R", data):
            raise ValueError("invalid terminal input")
        if data in (b"/usage", b"\r"):
            if data in sent:
                raise ValueError("duplicate terminal input")
            sent.add(data)
        terminal.write(data)

    def start():
        nonlocal terminal, screen, last, changed, last_read, spawned_at, received
        spawned_at = time.time()
        terminal = _spawn_terminal(argv, workspace, env, 160, 100)
        screen = _Screen(reply=send)
        last = screen.lines()
        changed = time.monotonic()
        last_read = None
        received = 0
        sent.clear()

    def read_until(end):
        nonlocal last, changed, last_read, received
        try:
            data = terminal.read(max(0, min(0.05, end - time.monotonic())))
        except EOFError:
            raise QuotaError("process_exit") from None
        if data:
            received += len(data)
            last_read = time.monotonic()
            screen.feed(data)
            current = screen.lines()
            if current != last:
                changed = time.monotonic()
                last = current
        elif not terminal.alive():
            raise QuotaError("process_exit")

    start()
    try:
        while time.monotonic() < deadline:
            read_until(deadline)
            if (not restarted and time.monotonic() - changed >= RESTART_STALL_SECS
                    and deadline - time.monotonic() >= RESTART_MIN_REMAINING):
                restarted = True
                _shutdown(terminal)
                terminal = None
                banner_escapes = 0
                start()
                continue
            text = "\n".join(last).lower()
            banner = "esc to dismiss" in text
            if banner and time.monotonic() - changed < 0.5:
                continue
            ready = (any(diagnostics.is_prompt(line) for line in last)
                     and any(" · " in line for line in last))
            # A login instruction in the header remains authoritative even on a
            # screen resembling the prompt; ordinary status hints do not.
            header = "\n".join(last[:next((i for i, line in enumerate(last) if diagnostics.is_prompt(line)), len(last))]).lower()
            filtered = [line for line in last if not line.strip().startswith(("┃", "│", "▌"))] if banner else last
            filtered_text = "\n".join(filtered).lower() if banner else text
            if re.search(diagnostics.LOGIN, header if ready and not banner else filtered_text):
                raise QuotaError("not_logged_in")
            choices = sum(bool(re.match(r"\s*[>›❯▸●] +\S", line)) for line in filtered)
            # Setup needs a question or visible choices, not a hint such as /theme.
            if (re.search(diagnostics.TRUST, text)
                    or ((choices >= 2 or (choices >= 1 and not ready)) and re.search(diagnostics.SETUP_WORDS, filtered_text))):
                raise QuotaError("setup_required")
            if banner:
                if banner_escapes >= 3:
                    raise QuotaError("timeout")
                send(b"\x1b")
                banner_escapes += 1
                changed = time.monotonic()
                continue
            if ready and time.monotonic() - changed >= 0.5:
                break
        else:
            raise QuotaError("timeout")
        phase, phase_at = 2, time.monotonic()
        send(b"/usage")
        echo_deadline = min(deadline, time.monotonic() + 3)
        while time.monotonic() < echo_deadline:
            read_until(echo_deadline)
            prompt = [i for i, line in enumerate(last) if re.fullmatch(r"\s*>\s*/usage\s*", line)]
            # Only the first candidate is safe: Enter selects it even when other
            # commands are listed. Ignore the input row itself.
            candidates = [m.group(1).lower() for i, line in enumerate(last) if len(prompt) == 1 and i > prompt[0]
                          for m in [re.match(r"\s*(?:[>›❯▸●]\s*|(?=/)|(?=usage(?:\s|$))|(?=[a-z][\w-]*\s{2,}))(/?[a-z][a-z0-9_-]*)(?:\s+.*|\s*)$", line, re.I)] if m]
            if len(prompt) == 1 and candidates and candidates[0].lstrip("/") == "usage" and time.monotonic() - changed >= 0.2:
                break
        else:
            raise QuotaError("usage_screen_missing")
        phase, phase_at = 3, time.monotonic()
        send(b"\r")
        while time.monotonic() < deadline:
            read_until(deadline)
            groups = _scan_groups(last)
            complete = ("Models & Quota" in "\n".join(last)
                        and any(line.strip().startswith("Account:") for line in last)
                        and set(groups) == set(_GROUPS.values())
                        and all(set(limits) == set(_LIMITS.values())
                                and all(entry == {"percent", "refresh"} for entry in limits.values())
                                for limits in groups.values()))
            if complete and time.monotonic() - changed >= 0.5:
                return list(last)
        groups = _scan_groups(last)
        gemini = groups.get("gemini", {})
        if ("Models & Quota" in "\n".join(last)
                and any(line.strip().startswith("Account:") for line in last)
                and set(gemini) == set(_LIMITS.values())
                and all(entry == {"percent", "refresh"} for entry in gemini.values())):
            return list(last)
        raise QuotaError("usage_screen_missing")
    except QuotaError as error:
        now = time.monotonic()
        # A missed screen at the deadline is reported as a timeout by the caller.
        if str(error) == "timeout" or (str(error) == "usage_screen_missing" and now >= deadline):
            groups = _scan_groups(last)
            # Numbers and fixed names only; never screen text.
            error.stall = {"phase": PHASES[phase - 1], "phase_secs": round(now - phase_at, 1),
                           "idle_secs": round(now - changed, 1), "groups": len(groups),
                           "limits": sum(len(limits) for limits in groups.values()),
                           "restarted": restarted, "marks": diagnostics.screen_marks(last),
                           "bytes": min(received, 100_000_000),
                           "read_idle_secs": None if last_read is None else round(now - last_read, 1),
                           "user_idle_secs": diagnostics.user_idle_secs(),
                           "locked": diagnostics.screen_locked(), "seen": _seen(last, groups),
                           "log": read_log(spawned_at, getattr(terminal, "pid", None))}
        raise
    finally:
        if terminal is not None:
            _shutdown(terminal, send if phase >= 2 else None)

