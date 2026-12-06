import errno
import os
import select
import signal
import struct
import subprocess
import sys

from quota_support.errors import QuotaError

if os.name == "posix":
    import fcntl
    import pty
    import termios


# Popen creates the session first. A fresh interpreter then acquires the
# controlling terminal before exec, avoiding preexec_fn in a threaded parent.
_LAUNCHER = """\
import fcntl, os, sys, termios
fd = int(sys.argv[1])
os.set_inheritable(fd, False)
try:
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    os.write(fd, b'ready')
    os.execvpe(sys.argv[2], sys.argv[2:], os.environ)
except BaseException:
    os.write(fd, b'error')
    os._exit(127)
"""


class PosixPtyProcess:
    def __init__(self, process, master):
        self._process = process
        self._master = master
        self._terminated = False
        self._closed = False

    @classmethod
    def spawn(cls, argv: list[str], cwd: str, env: dict[str, str], cols: int, rows: int) -> "PosixPtyProcess":
        if os.name != "posix":
            raise QuotaError("pty_unavailable")
        master = slave = read_fd = write_fd = None
        process = None
        try:
            master, slave = pty.openpty()
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            read_fd, write_fd = os.pipe()
            command = ([sys.executable, "--pty-exec", str(write_fd), *argv]
                       if getattr(sys, "frozen", False) else
                       [sys.executable, "-c", _LAUNCHER, str(write_fd), *argv])
            process = subprocess.Popen(
                command,
                stdin=slave, stdout=slave, stderr=slave, cwd=cwd, env=env,
                close_fds=True, pass_fds=(write_fd,), start_new_session=True,
            )
            os.close(slave)
            slave = None
            os.close(write_fd)
            write_fd = None
            status = b""
            while True:
                chunk = os.read(read_fd, 16)
                if not chunk:
                    break
                status += chunk
            if status != b"ready":
                raise OSError("terminal setup or exec failed")
            result = cls(process, master)
            master = None
            return result
        except (OSError, ValueError, TypeError, OverflowError, struct.error) as error:
            if process is not None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except PermissionError:
                    if process.poll() is None:
                        process.kill()
                except ProcessLookupError:
                    pass
                process.wait()
            raise QuotaError("pty_unavailable") from error
        finally:
            for fd in (master, slave, read_fd, write_fd):
                if fd is not None:
                    os.close(fd)

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            view = view[os.write(self._master, view):]

    def read(self, timeout: float) -> bytes:
        if not select.select([self._master], [], [], max(0, timeout))[0]:
            return b""
        try:
            data = os.read(self._master, 65536)
        except OSError as error:
            if error.errno == errno.EIO:
                raise EOFError from None
            raise
        if not data:
            raise EOFError
        return data

    def alive(self) -> bool:
        if self._closed or self._process.returncode is not None:
            return False
        # Observe exit without reaping: the leader's PID must remain reserved
        # until its process group has been signalled.
        if hasattr(os, "waitid") and hasattr(os, "WNOWAIT"):
            return os.waitid(os.P_PID, self._process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
        try:
            os.kill(self._process.pid, 0)
            return True
        except ProcessLookupError:
            return False

    def terminate_tree(self) -> None:
        if self._terminated or self._closed:
            return
        from quota_support.process_group import _kill_metadata_group
        if self._master is not None:
            os.close(self._master)
            self._master = None
        try:
            _kill_metadata_group(self._process, self._process.pid)
        finally:
            # Never signal this numeric group again after a possible reap.
            self._terminated = True

    def close(self) -> None:
        if self._closed:
            return
        try:
            self.terminate_tree()
        finally:
            self._closed = True
            if self._master is not None:
                os.close(self._master)
                self._master = None
            try:
                self._process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self.terminate_tree()
        finally:
            self.close()
