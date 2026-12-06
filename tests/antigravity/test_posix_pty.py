import os
from pathlib import Path
import sys
import time
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quota_support.errors import QuotaError
from quota_support.posix_pty import PosixPtyProcess


@unittest.skipUnless(os.name == "posix", "requires POSIX")
class PosixPtyTests(unittest.TestCase):
    def spawn(self, code):
        return PosixPtyProcess.spawn([sys.executable, "-u", "-c", code], os.getcwd(), dict(os.environ), 91, 37)

    def read_until(self, process, marker):
        output = b""
        deadline = time.monotonic() + 5
        while marker not in output and time.monotonic() < deadline:
            output += process.read(0.2)
        self.assertIn(marker, output)
        return output

    def test_terminal_input_output_and_eof(self):
        code = ("import os, sys; s = os.get_terminal_size(0); "
                "print(s.columns, s.lines, os.isatty(0), os.ttyname(0), flush=True); "
                "print('received:' + input(), flush=True)")
        with self.spawn(code) as process:
            self.read_until(process, b"91 37 True")
            process.write(b"hello\n")
            self.read_until(process, b"received:hello")
            deadline = time.monotonic() + 5
            with self.assertRaises(EOFError):
                while time.monotonic() < deadline:
                    process.read(0.2)
            self.assertFalse(process.alive())

    def test_controlling_terminal_and_timeout(self):
        with self.spawn("import os, time; print(os.open('/dev/tty', os.O_RDWR), flush=True); time.sleep(10)") as process:
            self.read_until(process, b"\r\n")
            self.assertEqual(process.read(0.05), b"")
            self.assertTrue(process.alive())

    def test_tree_and_bounded_idempotent_close(self):
        code = ("import subprocess, sys, time; "
                "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
                "print(p.pid, flush=True); time.sleep(60)")
        process = self.spawn(code)
        try:
            pid = int(self.read_until(process, b"\r\n").strip())
            process.terminate_tree()
            process.terminate_tree()
            start = time.monotonic()
            process.close()
            process.close()
            self.assertLess(time.monotonic() - start, 2)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                # Linux containers may retain an orphaned zombie indefinitely.
                stat = Path(f"/proc/{pid}/stat")
                if stat.exists() and stat.read_text().split(') ')[1].startswith('Z '):
                    break
                time.sleep(0.05)
            else:
                self.fail("grandchild survived")
        finally:
            process.close()

    def test_spawn_failure(self):
        with self.assertRaises(QuotaError):
            PosixPtyProcess.spawn(["/nonexistent/executable"], os.getcwd(), dict(os.environ), 80, 24)

    def test_frozen_launcher_and_early_exit(self):
        from quota_support.posix_pty import _LAUNCHER
        with tempfile.TemporaryDirectory() as folder:
            launcher = Path(folder) / "backend"
            launcher.write_text(f"#!{sys.executable}\nimport sys\nassert sys.argv[1] == '--pty-exec'\nsys.argv = sys.argv[1:]\n" + _LAUNCHER)
            launcher.chmod(0o755)
            with patch.object(sys, "executable", str(launcher)), patch.object(sys, "frozen", True, create=True):
                with PosixPtyProcess.spawn(["/bin/echo", "pty-ok"], folder, dict(os.environ), 80, 24) as process:
                    self.read_until(process, b"pty-ok")
                launcher.write_text(f"#!{sys._base_executable}\n")
                with self.assertRaises(QuotaError):
                    PosixPtyProcess.spawn(["/bin/echo", "unused"], folder, dict(os.environ), 80, 24)

    def test_close_running_child(self):
        process = self.spawn("import time; time.sleep(60)")
        start = time.monotonic()
        process.close()
        self.assertLess(time.monotonic() - start, 2)
        process.close()
