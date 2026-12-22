"""Launch and stop GUI commands inside an owned Windows Job Object."""

import _winapi
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
import math
import msvcrt
import os
import subprocess
import threading
import time

from dynamix.health_windows import WorkerJob


_USE_STD_HANDLES = 0x100
_EXTENDED_STARTUPINFO_PRESENT = 0x80000
_CREATE_UNICODE_ENVIRONMENT = 0x400
_HANDLE_LIST = 0x20002
_JOB_LIST = 0x2000D
_QUERY_LIMITED_INFORMATION = 0x1000


class _StartupInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("reserved", wintypes.LPWSTR),
        ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR),
        ("x", wintypes.DWORD), ("y", wintypes.DWORD),
        ("width", wintypes.DWORD), ("height", wintypes.DWORD),
        ("columns", wintypes.DWORD), ("rows", wintypes.DWORD),
        ("fill", wintypes.DWORD), ("flags", wintypes.DWORD),
        ("show", wintypes.WORD), ("reserved_size", wintypes.WORD),
        ("reserved_pointer", ctypes.c_void_p), ("stdin", wintypes.HANDLE),
        ("stdout", wintypes.HANDLE), ("stderr", wintypes.HANDLE),
    ]


class _StartupInfoEx(ctypes.Structure):
    _fields_ = [("startup", _StartupInfo), ("attributes", ctypes.c_void_p)]


class _ProcessInfo(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE),
                ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


_api = ctypes.WinDLL("kernel32", use_last_error=True)
_api.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                                   ctypes.POINTER(ctypes.c_size_t)]
_api.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
                                          ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
_api.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
_api.DeleteProcThreadAttributeList.restype = None
_api.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                ctypes.POINTER(_StartupInfoEx), ctypes.POINTER(_ProcessInfo)]


def _create_in_job(cmd, cwd, output, job, *, env=None):
    """Apply job membership at process creation, including for Python's venv launcher."""
    if not cmd:
        raise ValueError("A Windows job requires a command.")
    size = ctypes.c_size_t()
    _api.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
    attributes = ctypes.create_string_buffer(size.value)
    if not _api.InitializeProcThreadAttributeList(attributes, 2, 0, ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())

    process = _ProcessInfo()
    with ExitStack() as process_owner:
        with ExitStack() as cleanup:
            cleanup.callback(_api.DeleteProcThreadAttributeList, attributes)
            input_file = cleanup.enter_context(open(os.devnull, "rb"))
            parent = _winapi.GetCurrentProcess()
            inherited = []
            for file in (input_file, output):
                duplicate = _winapi.DuplicateHandle(parent, msvcrt.get_osfhandle(file.fileno()), parent,
                                                    0, True, _winapi.DUPLICATE_SAME_ACCESS)
                cleanup.callback(_winapi.CloseHandle, duplicate)
                inherited.append(duplicate)
            handles = (wintypes.HANDLE * 2)(*inherited)
            jobs = (wintypes.HANDLE * 1)(job.handle)
            for kind, value in ((_HANDLE_LIST, handles), (_JOB_LIST, jobs)):
                if not _api.UpdateProcThreadAttribute(attributes, 0, kind, value, ctypes.sizeof(value), None, None):
                    raise ctypes.WinError(ctypes.get_last_error())

            startup = _StartupInfoEx()
            startup.startup.size = ctypes.sizeof(startup)
            startup.startup.flags = _USE_STD_HANDLES
            startup.startup.stdin, startup.startup.stdout = inherited
            startup.startup.stderr = startup.startup.stdout
            startup.attributes = ctypes.addressof(attributes)
            command = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))
            flags = _EXTENDED_STARTUPINFO_PRESENT
            environment = None
            if env is not None:
                entries = [f"{name}={env[name]}" for name in sorted(env, key=str.upper)]
                environment = ctypes.create_unicode_buffer("\0".join(entries) + "\0\0")
                flags |= _CREATE_UNICODE_ENVIRONMENT
            if not _api.CreateProcessW(None, command, None, None, True, flags,
                                       environment, cwd, ctypes.byref(startup), ctypes.byref(process)):
                raise ctypes.WinError(ctypes.get_last_error())
            process_owner.callback(_winapi.CloseHandle, process.process)
            _winapi.CloseHandle(process.thread)
        process_owner.pop_all()
    return process


def _signaled(handle, timeout_ms=0):
    result = _winapi.WaitForSingleObject(handle, timeout_ms)
    if result == _winapi.WAIT_OBJECT_0:
        return True
    if result == _winapi.WAIT_TIMEOUT:
        return False
    raise OSError(f"Unexpected Windows wait result {result}.")


class WindowsJobProcess:
    """Keep the job alive until its last worker exits, even if its GUI session disappears."""

    def __init__(self, cmd, cwd, output, *, env=None):
        self.args = list(cmd)
        self._lock = threading.Lock()
        self._member_handles = {}
        self._termination_sent = False
        self._closed = False
        self._returncode = None
        self._process = None
        self._job = WorkerJob()
        try:
            info = _create_in_job(cmd, cwd, output, self._job, env=env)
            self._process, self.pid = info.process, info.pid
            threading.Thread(target=self._reap, name=f"dynamix-job-{self.pid}", daemon=True).start()
        except BaseException:
            try:
                self._job.close()
            finally:
                if self._process is not None:
                    _winapi.CloseHandle(self._process)
            raise

    def _poll(self):
        if self._returncode is None and _signaled(self._process):
            self._returncode = _winapi.GetExitCodeProcess(self._process)
        return self._returncode

    def poll(self):
        """Return the direct command's exit code, as with subprocess.Popen."""
        with self._lock:
            return self._poll()

    def wait(self, timeout=None):
        deadline = None if timeout is None else time.monotonic() + timeout
        while (code := self.poll()) is None:
            if deadline is not None and time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(self.args, timeout)
            time.sleep(.005)
        return code

    def _release(self):
        for pid, handle in list(self._member_handles.items()):
            _winapi.CloseHandle(handle)
            del self._member_handles[pid]
        if self._process is not None:
            _winapi.CloseHandle(self._process)
            self._process = None
        self._job.close()
        self._closed = True

    def _tree_returncode(self):
        code = self._poll()
        if self._closed:
            return code
        if code is None or self._job.active_count() or any(not _signaled(h) for h in self._member_handles.values()):
            return None
        self._release()
        return code

    def tree_returncode(self):
        with self._lock:
            return self._tree_returncode()

    def _reap(self):
        # A disconnected Streamlit session can drop its Job while processes still run.
        while True:
            try:
                if self.tree_returncode() is not None:
                    return
            except OSError:
                # Keep the job handle alive. The GUI can report and retry a failed Stop.
                pass
            time.sleep(.1)

    def _capture_members(self, deadline):
        for pid in self._job.member_pids():
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out identifying Windows job members.")
            if pid in self._member_handles:
                continue
            try:
                handle = _winapi.OpenProcess(_QUERY_LIMITED_INFORMATION | _winapi.SYNCHRONIZE, False, pid)
            except OSError:
                if pid in self._job.member_pids():
                    raise
                continue  # The member exited before OpenProcess.
            try:
                if self._job.contains(handle):
                    self._member_handles[pid] = handle
                    continue
                if pid in self._job.member_pids():
                    raise OSError("Could not bind a running process to the Windows job.")
            finally:
                if pid not in self._member_handles:
                    _winapi.CloseHandle(handle)

    def stop(self, timeout):
        """Return whether Stop owned the outcome. Raise if termination remains unconfirmed."""
        deadline = time.monotonic() + timeout
        with self._lock:
            if self._tree_returncode() is not None:
                # A failed request can be followed by a natural exit before the retry.
                return self._termination_sent
            if not self._termination_sent:
                self._job.freeze_admission()
                self._capture_members(deadline)
                self._job.terminate()
                self._termination_sent = True
            for handle in [self._process, *self._member_handles.values()]:
                remaining = max(0, math.ceil((deadline - time.monotonic()) * 1000))
                if not _signaled(handle, remaining):
                    raise TimeoutError("Timed out waiting for Windows job processes to exit.")
            while self._tree_returncode() is None:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Windows still reports active job members after Stop.")
                time.sleep(.005)
            return True
