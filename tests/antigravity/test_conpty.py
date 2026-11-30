import ctypes
from ctypes import wintypes
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quota_support.conpty import ConPtyProcess


@unittest.skipUnless(os.name == "nt", "Windows only")
class ConPtyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def spawn(self, code):
        script = self.path / "child.py"
        script.write_text(code, encoding="utf-8")
        proc = ConPtyProcess.spawn([sys.executable, str(script)], str(self.path), dict(os.environ), 91, 37)
        self.addCleanup(proc.close)
        return proc

    def wait_file(self, path):
        deadline = time.monotonic() + 10
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(path.exists())

    def test_io_size_and_eof(self):
        target = self.path / "input.txt"
        proc = self.spawn("import os, sys\nprint('SIZE', *os.get_terminal_size(), flush=True)\ns = input()\nopen('input.txt', 'w').write(s)\nprint('DONE', flush=True)\n")
        output = b""
        deadline = time.monotonic() + 10
        while b"SIZE 91 37" not in output and time.monotonic() < deadline:
            output += proc.read(0.1)
        self.assertIn(b"SIZE 91 37", output)
        proc.write(b"hello world\r")
        self.wait_file(target)
        self.assertEqual(target.read_text(), "hello world")
        while time.monotonic() < deadline:
            try:
                output += proc.read(0.1)
            except EOFError:
                break
        else:
            self.fail("EOF not received")
        self.assertIn(b"DONE", output)

    def test_without_parent_console(self):
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if not pythonw.exists():
            self.skipTest("pythonw is unavailable")
        result = self.path / "result.txt"
        code = ("import unittest, io; "
                "suite = unittest.defaultTestLoader.loadTestsFromName("
                "'tests.antigravity.test_conpty.ConPtyTests.test_tree_close_and_windows'); "
                "r = unittest.TextTestRunner(stream=io.StringIO()).run(suite); "
                f"open({str(result)!r}, 'w').write(str(r.wasSuccessful()))")
        child = subprocess.Popen([str(pythonw), "-c", code], cwd=str(Path(__file__).resolve().parents[2]),
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            self.assertEqual(child.wait(timeout=15), 0)
            self.assertEqual(result.read_text(), "True")
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()

    def test_tree_close_and_windows(self):
        pidfile = self.path / "pid.txt"
        proc = self.spawn("import subprocess, sys, time\np = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nopen('pid.txt', 'w').write(str(p.pid))\ntime.sleep(60)\n")
        self.wait_file(pidfile)
        pid = int(pidfile.read_text())
        user = ctypes.WinDLL("user32", use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
        user.IsWindowVisible.argtypes = [wintypes.HWND]
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        visible = []
        @callback_type
        def callback(hwnd, _):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value in (proc.pid, pid) and user.IsWindowVisible(hwnd):
                visible.append(hwnd)
            return True
        user.EnumWindows(callback, 0)
        self.assertEqual(visible, [])
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x100000, False, pid)
        self.assertTrue(handle)
        try:
            proc.terminate_tree()
            proc.terminate_tree()
            self.assertEqual(kernel.WaitForSingleObject(handle, 5000), 0)
            start = time.monotonic()
            proc.close()
            proc.close()
            self.assertLess(time.monotonic() - start, 2)
        finally:
            kernel.CloseHandle(handle)


if __name__ == "__main__":
    unittest.main()
