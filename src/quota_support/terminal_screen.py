"""Terminal screen buffer used by the Antigravity session."""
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
