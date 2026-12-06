"""Terminal screen state used by the Antigravity session."""
import codecs
import re
import unicodedata


class _Screen:
    def __init__(self, columns=160, rows=100, reply=None):
        self.columns, self.rows = columns, rows
        self.reply = reply
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        self.main = self._blank()
        self.alt = self._blank()
        self.cells = self.main
        self.x = self.y = 0
        self.top, self.bottom = 0, rows - 1
        self.state = "text"
        self.sequence = ""
        self.wrap = False
        self.saved = (0, 0)

    def _blank(self):
        return [[" "] * self.columns for _ in range(self.rows)]

    def lines(self):
        return ["".join(row).rstrip() for row in self.cells]

    def _index(self):
        if self.y == self.bottom:
            del self.cells[self.top]
            self.cells.insert(self.bottom, [" "] * self.columns)
        else:
            self.y = min(self.rows - 1, self.y + 1)

    def _reverse(self):
        if self.y == self.top:
            del self.cells[self.bottom]
            self.cells.insert(self.top, [" "] * self.columns)
        else:
            self.y = max(0, self.y - 1)

    def _put(self, ch):
        width = 0 if unicodedata.combining(ch) else (2 if unicodedata.east_asian_width(ch) in "WF" else 1)
        if width == 0:
            if self.x:
                self.cells[self.y][self.x - 1] += ch
            return
        if self.wrap or self.x + width > self.columns:
            self.x = 0
            self._index()
            self.wrap = False
        self.cells[self.y][self.x] = ch
        if width == 2:
            self.cells[self.y][self.x + 1] = ""
        self.x += width
        if self.x >= self.columns:
            self.x = self.columns - 1
            self.wrap = True

    def feed(self, data):
        for ch in self.decoder.decode(data):
            if self.state == "string":
                if ch == "\x07":
                    self.state = "text"
                elif ch == "\x1b":
                    self.state = "string_escape"
                continue
            if self.state == "string_escape":
                self.state = "text" if ch == "\\" else "string"
                continue
            if self.state == "escape":
                self.state = "text"
                if ch == "[":
                    self.state, self.sequence = "csi", ""
                elif ch in "]P_^":
                    self.state = "string"
                elif ch == "D":
                    self._index()
                elif ch == "M":
                    self._reverse()
                elif ch == "E":
                    self.x = 0
                    self._index()
                elif ch == "7":
                    self.saved = (self.x, self.y)
                elif ch == "8":
                    self.x, self.y = self.saved
                continue
            if self.state == "csi":
                if "@" <= ch <= "~":
                    self._csi(self.sequence, ch)
                    self.state = "text"
                elif len(self.sequence) < 128:
                    self.sequence += ch
                else:
                    self.state = "text"
                continue
            if ch == "\x1b":
                self.state = "escape"
            elif ch == "\r":
                self.x, self.wrap = 0, False
            elif ch == "\n":
                self._index()
                self.wrap = False
            elif ch == "\b":
                self.x, self.wrap = max(0, self.x - 1), False
            elif ch == "\t":
                self.x, self.wrap = min(self.columns - 1, (self.x // 8 + 1) * 8), False
            elif ch >= " " and ch != "\x7f":
                self._put(ch)

    def _csi(self, seq, final):
        private = seq.startswith("?")
        if private:
            seq = seq[1:]
        if not re.fullmatch(r"[0-9;]*", seq):
            return
        nums = [int(item) if item else 0 for item in seq.split(";")]
        n = nums[0] or 1
        self.wrap = False
        if private and final in "hl":
            if any(v in (47, 1047, 1049) for v in nums):
                if final == "h":
                    self.saved = (self.x, self.y)
                    self.alt = self._blank()
                    self.cells = self.alt
                    self.x = self.y = 0
                else:
                    self.cells = self.main
                    self.x, self.y = self.saved
            return
        if final in "Hf":
            self.y = min(self.rows - 1, n - 1)
            self.x = min(self.columns - 1, (nums[1] if len(nums) > 1 and nums[1] else 1) - 1)
        elif final in "ABCD":
            if final == "A": self.y = max(0, self.y - n)
            if final == "B": self.y = min(self.rows - 1, self.y + n)
            if final == "C": self.x = min(self.columns - 1, self.x + n)
            if final == "D": self.x = max(0, self.x - n)
        elif final in "EF":
            self.y = max(0, min(self.rows - 1, self.y + (n if final == "E" else -n)))
            self.x = 0
        elif final in "G`": self.x = min(self.columns - 1, n - 1)
        elif final == "d": self.y = min(self.rows - 1, n - 1)
        elif final == "r":
            bottom = nums[1] if len(nums) > 1 and nums[1] else self.rows
            if 1 <= n < bottom <= self.rows:
                self.top, self.bottom = n - 1, bottom - 1
                self.x = self.y = 0
        elif final == "K":
            start, end = (self.x, self.columns) if nums[0] == 0 else ((0, self.x + 1) if nums[0] == 1 else (0, self.columns))
            self.cells[self.y][start:end] = [" "] * (end - start)
        elif final == "J":
            if nums[0] in (2, 3):
                for row in self.cells: row[:] = [" "] * self.columns
            else:
                indices = range(self.y, self.rows) if nums[0] == 0 else range(0, self.y + 1)
                for y in indices:
                    start = self.x if y == self.y and nums[0] == 0 else 0
                    end = self.x + 1 if y == self.y and nums[0] == 1 else self.columns
                    self.cells[y][start:end] = [" "] * (end - start)
        elif final in "X@P":
            row = self.cells[self.y]
            n = min(n, self.columns - self.x)
            if final == "X": row[self.x:self.x+n] = [" "] * n
            elif final == "@": row[self.x:] = ([" "] * n + row[self.x:])[:self.columns-self.x]
            else: row[self.x:] = row[self.x+n:] + [" "] * n
        elif final in "LM" and self.top <= self.y <= self.bottom:
            for _ in range(min(n, self.bottom - self.y + 1)):
                if final == "L":
                    del self.cells[self.bottom]
                    self.cells.insert(self.y, [" "] * self.columns)
                else:
                    del self.cells[self.y]
                    self.cells.insert(self.bottom, [" "] * self.columns)
        elif final == "n" and nums[0] == 6 and self.reply:
            self.reply(f"\x1b[{self.y + 1};{self.x + 1}R".encode("ascii"))


def _spawn_terminal(argv, cwd, env, cols, rows):
    import os
    if os.name == "nt":
        from quota_support.conpty import ConPtyProcess
        return ConPtyProcess.spawn(argv, cwd, env, cols, rows)
    from quota_support.posix_pty import PosixPtyProcess
    return PosixPtyProcess.spawn(argv, cwd, env, cols, rows)


def capture_usage_screen(binary: str, workspace: str, *, timeout: float = 30.0) -> list[str]:
    return _capture_usage_screen([binary], workspace, timeout=timeout)


def _capture_usage_screen(argv, workspace, *, timeout=30.0):
    import os
    import time
    from external_process import environment
    from quota_support.errors import QuotaError

    deadline = time.monotonic() + max(0, timeout)
    os.makedirs(workspace, exist_ok=True)
    env = environment()
    env.update(AGY_CLI_DISABLE_AUTO_UPDATE="1", TERM="xterm-256color")
    terminal = _spawn_terminal(argv, workspace, env, 160, 100)
    sent = set()
    phase = 1
    banner_escapes = 0

    def send(data):
        if data not in (b"/usage", b"\r", b"\x1b", b"\x03", b"\x04") and not re.fullmatch(rb"\x1b\[\d+;\d+R", data):
            raise ValueError("invalid terminal input")
        if data in (b"/usage", b"\r"):
            if data in sent:
                raise ValueError("duplicate terminal input")
            sent.add(data)
        terminal.write(data)

    screen = _Screen(reply=send)
    last = screen.lines()
    changed = time.monotonic()

    def read_until(end):
        nonlocal last, changed
        try:
            data = terminal.read(max(0, min(0.05, end - time.monotonic())))
        except EOFError:
            raise QuotaError("process_exit") from None
        if data:
            screen.feed(data)
            current = screen.lines()
            if current != last:
                changed = time.monotonic()
                last = current
        elif not terminal.alive():
            raise QuotaError("process_exit")

    try:
        while time.monotonic() < deadline:
            read_until(deadline)
            text = "\n".join(last).lower()
            banner = "esc to dismiss" in text
            if banner and time.monotonic() - changed < 0.5:
                continue
            ready = (any(re.fullmatch(r"\s*>\s*", line) for line in last)
                     and any(" · " in line for line in last))
            # A login instruction in the header remains authoritative even on a
            # screen resembling the prompt; ordinary status hints do not.
            header = "\n".join(last[:next((i for i, line in enumerate(last) if re.fullmatch(r"\s*>\s*", line)), len(last))]).lower()
            login = r"\b(sign\s*in|log\s*in|login|authenticate|authentication)\b|https?://\S*(?:auth|login|signin)"
            filtered = [line for line in last if not line.strip().startswith(("┃", "│", "▌"))] if banner else last
            filtered_text = "\n".join(filtered).lower() if banner else text
            if re.search(login, header if ready and not banner else filtered_text):
                raise QuotaError("not_logged_in")
            choices = sum(bool(re.match(r"\s*[>›❯▸●] +\S", line)) for line in filtered)
            # Setup needs a question or visible choices, not a hint such as /theme.
            if (re.search(r"\bdo you trust\b|\(\s*y\s*/\s*n\s*\)|\byes\s*/\s*no\b", text)
                    or (choices >= 2 and re.search(r"\b(theme|color|colour|inline|trust|setup)\b", filtered_text))):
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
        phase = 2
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
        phase = 3
        send(b"\r")
        while time.monotonic() < deadline:
            read_until(deadline)
            from quota_support.antigravity_screen import _GROUPS, _LIMITS
            groups = {}
            group = limit = None
            for raw in last:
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
            complete = ("Models & Quota" in "\n".join(last)
                        and any(line.strip().startswith("Account:") for line in last)
                        and set(groups) == set(_GROUPS.values())
                        and all(set(limits) == set(_LIMITS.values())
                                and all(entry == {"percent", "refresh"} for entry in limits.values())
                                for limits in groups.values()))
            if complete and time.monotonic() - changed >= 0.5:
                return list(last)
        raise QuotaError("usage_screen_missing")
    finally:
        try:
            if phase >= 2 and terminal.alive():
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
