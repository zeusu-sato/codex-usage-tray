import ctypes
from ctypes import wintypes
import os
import queue
import subprocess
import threading
import time

from quota_support.errors import QuotaError


class COORD(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
                ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
                ("x", wintypes.DWORD), ("y", wintypes.DWORD),
                ("xsize", wintypes.DWORD), ("ysize", wintypes.DWORD),
                ("xchars", wintypes.DWORD), ("ychars", wintypes.DWORD),
                ("fill", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("show", wintypes.WORD), ("reserved2size", wintypes.WORD),
                ("reserved2", ctypes.c_void_p), ("stdin", wintypes.HANDLE),
                ("stdout", wintypes.HANDLE), ("stderr", wintypes.HANDLE)]


class STARTUPINFOEX(ctypes.Structure):
    _fields_ = [("startup", STARTUPINFO), ("attributes", ctypes.c_void_p)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


class BasicLimits(ctypes.Structure):
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD), ("min_ws", ctypes.c_size_t),
                ("max_ws", ctypes.c_size_t), ("active", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD)]


class IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in
                ("read_ops", "write_ops", "other_ops", "read", "write", "other")]


class ExtendedLimits(ctypes.Structure):
    _fields_ = [("basic", BasicLimits), ("io", IoCounters),
                ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t)]


def _kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    h = wintypes.HANDLE
    p = ctypes.c_void_p
    d = wintypes.DWORD
    signatures = {
        "CreatePipe": ([ctypes.POINTER(h), ctypes.POINTER(h), p, d], wintypes.BOOL),
        "CreatePseudoConsole": ([COORD, h, h, d, ctypes.POINTER(h)], ctypes.c_long),
        "ClosePseudoConsole": ([h], None),
        "InitializeProcThreadAttributeList": ([p, d, d, ctypes.POINTER(ctypes.c_size_t)], wintypes.BOOL),
        "UpdateProcThreadAttribute": ([p, d, ctypes.c_size_t, p, ctypes.c_size_t, p, p], wintypes.BOOL),
        "DeleteProcThreadAttributeList": ([p], None),
        "CreateProcessW": ([wintypes.LPCWSTR, wintypes.LPWSTR, p, p, wintypes.BOOL, d, p, wintypes.LPCWSTR, p, ctypes.POINTER(PROCESS_INFORMATION)], wintypes.BOOL),
        "CreateJobObjectW": ([p, wintypes.LPCWSTR], h),
        "SetInformationJobObject": ([h, ctypes.c_int, p, d], wintypes.BOOL),
        "AssignProcessToJobObject": ([h, h], wintypes.BOOL),
        "TerminateJobObject": ([h, wintypes.UINT], wintypes.BOOL),
        "TerminateProcess": ([h, wintypes.UINT], wintypes.BOOL),
        "ResumeThread": ([h], d),
        "CloseHandle": ([h], wintypes.BOOL),
        "ReadFile": ([h, p, d, ctypes.POINTER(d), p], wintypes.BOOL),
        "WriteFile": ([h, p, d, ctypes.POINTER(d), p], wintypes.BOOL),
        "WaitForSingleObject": ([h, d], d),
    }
    for name, (args, result) in signatures.items():
        function = getattr(k, name)
        function.argtypes, function.restype = args, result
    return k


class ConPtyProcess:
    @classmethod
    def spawn(cls, argv, cwd, env, cols, rows):
        if os.name != "nt":
            raise QuotaError("pty_unavailable")
        obj = cls()
        obj._input = obj._output = obj._pty = obj._job = None
        obj._process = obj._thread = None
        obj._attributes = None
        obj._reader = None
        obj._closer = None
        obj._stop = threading.Event()
        obj._queue = queue.Queue()
        obj._eof = False
        obj._closed = False
        input_read = output_write = None
        try:
            if not (1 <= cols <= 32767 and 1 <= rows <= 32767):
                raise ValueError("invalid terminal size")
            obj._k = _kernel()
            k = obj._k
            ir, iw, or_, ow = (wintypes.HANDLE() for _ in range(4))
            if not k.CreatePipe(ctypes.byref(ir), ctypes.byref(iw), None, 0):
                raise OSError()
            input_read, obj._input = ir, iw
            if not k.CreatePipe(ctypes.byref(or_), ctypes.byref(ow), None, 0):
                raise OSError()
            obj._output, output_write = or_, ow
            pty = wintypes.HANDLE()
            if k.CreatePseudoConsole(COORD(cols, rows), ir, ow, 0, ctypes.byref(pty)) != 0:
                raise OSError()
            obj._pty = pty
            obj._reader = threading.Thread(target=obj._read_output, daemon=True)
            obj._reader.start()
            k.CloseHandle(input_read); input_read = None
            k.CloseHandle(output_write); output_write = None
            size = ctypes.c_size_t()
            k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value)
            if not k.InitializeProcThreadAttributeList(buffer, 1, 0, ctypes.byref(size)):
                raise OSError()
            obj._attributes = buffer
            if not k.UpdateProcThreadAttribute(buffer, 0, 0x00020016, pty, ctypes.sizeof(pty), None, None):
                raise OSError()
            obj._job = k.CreateJobObjectW(None, None)
            limits = ExtendedLimits()
            limits.basic.flags = 0x2000
            if not obj._job or not k.SetInformationJobObject(obj._job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise OSError()
            startup = STARTUPINFOEX()
            startup.startup.cb = ctypes.sizeof(startup)
            startup.startup.flags = 0x101
            startup.startup.show = 0
            startup.attributes = ctypes.cast(buffer, ctypes.c_void_p)
            command = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
            environment = ctypes.create_unicode_buffer("\0".join(f"{key}={value}" for key, value in sorted(env.items(), key=lambda item: item[0].upper())) + "\0\0")
            pi = PROCESS_INFORMATION()
            if not k.CreateProcessW(None, command, None, None, False, 0x00080000 | 0x00000400 | 0x00000004, environment, cwd, ctypes.byref(startup), ctypes.byref(pi)):
                raise OSError()
            obj._process, obj._thread, obj.pid = pi.process, pi.thread, pi.pid
            if not k.AssignProcessToJobObject(obj._job, obj._process):
                k.TerminateProcess(obj._process, 1)
                raise OSError()
            obj._closer = threading.Thread(target=obj._close_pty_when_done, daemon=True)
            obj._closer.start()
            if k.ResumeThread(obj._thread) == 0xFFFFFFFF:
                raise OSError()
            return obj
        except Exception as exc:
            if input_read and hasattr(obj, "_k"):
                obj._k.CloseHandle(input_read)
            if output_write and hasattr(obj, "_k"):
                obj._k.CloseHandle(output_write)
            if hasattr(obj, "_k"):
                obj.close()
            raise QuotaError("pty_unavailable") from exc

    def _read_output(self):
        buf = ctypes.create_string_buffer(65536)
        count = wintypes.DWORD()
        try:
            while self._k.ReadFile(self._output, buf, len(buf), ctypes.byref(count), None) and count.value:
                self._queue.put(buf.raw[:count.value])
        finally:
            self._queue.put(None)

    def _close_pty_when_done(self):
        while not self._stop.wait(0.05) and self.alive():
            pass
        if self._pty:
            self._k.ClosePseudoConsole(self._pty)
            self._pty = None

    def write(self, data):
        while data:
            count = wintypes.DWORD()
            buf = ctypes.create_string_buffer(data)
            if not self._k.WriteFile(self._input, buf, len(data), ctypes.byref(count), None) or not count.value:
                raise OSError(ctypes.get_last_error(), "ConPTY write failed")
            data = data[count.value:]

    def read(self, timeout):
        deadline = time.monotonic() + max(0, timeout)
        while True:
            if self._eof:
                if not self.alive():
                    raise EOFError
                time.sleep(min(0.01, max(0, deadline - time.monotonic())))
                if time.monotonic() >= deadline:
                    return b""
                continue
            try:
                data = self._queue.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                return b""
            if data is None:
                self._eof = True
            else:
                return data

    def alive(self):
        return bool(self._process and self._k.WaitForSingleObject(self._process, 0) == 0x102)

    def terminate_tree(self):
        if self._job:
            self._k.TerminateJobObject(self._job, 1)

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.terminate_tree()
        if self._input:
            self._k.CloseHandle(self._input); self._input = None
        if self._closer:
            self._stop.set()
            self._closer.join(1.0)
        elif self._pty:
            self._k.ClosePseudoConsole(self._pty); self._pty = None
        if self._output:
            self._k.CloseHandle(self._output); self._output = None
        if self._reader:
            self._reader.join(0.2)
        for name in ("_process", "_thread", "_job"):
            handle = getattr(self, name)
            if handle:
                self._k.CloseHandle(handle)
                setattr(self, name, None)
        if self._attributes is not None:
            self._k.DeleteProcThreadAttributeList(self._attributes)
            self._attributes = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.terminate_tree()
        self.close()

