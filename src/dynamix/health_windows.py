"""Own a Windows Job Object and its process tree."""

import ctypes
from ctypes import wintypes
import time


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
        ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t), ("active_process_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority_class", wintypes.DWORD),
        ("scheduling_class", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io_counters", ctypes.c_ulonglong * 6),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t), ("peak_job_memory", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("times", ctypes.c_longlong * 4), ("page_faults", wintypes.DWORD),
        ("total", wintypes.DWORD), ("active", wintypes.DWORD), ("terminated", wintypes.DWORD),
    ]


_LIMIT_ACTIVE_PROCESS = 0x0008
_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_BASIC_ACCOUNTING = 1
_BASIC_PROCESS_ID_LIST = 3
_EXTENDED_LIMITS = 9
_ERROR_MORE_DATA = 234


class WorkerJob:
    def __init__(self):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        handle, dword = wintypes.HANDLE, wintypes.DWORD
        self.api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        self.api.CreateJobObjectW.restype = handle
        self.api.SetInformationJobObject.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, dword]
        self.api.QueryInformationJobObject.argtypes = [handle, ctypes.c_int, ctypes.c_void_p, dword, ctypes.c_void_p]
        self.api.AssignProcessToJobObject.argtypes = [handle, handle]
        self.api.TerminateJobObject.argtypes = [handle, wintypes.UINT]
        self.api.IsProcessInJob.argtypes = [handle, handle, ctypes.POINTER(wintypes.BOOL)]
        self.api.CloseHandle.argtypes = [handle]
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self._set_limits(_LIMIT_KILL_ON_JOB_CLOSE)
        except OSError:
            self.close()
            raise

    def _set_limits(self, flags):
        limits = _ExtendedLimits()
        limits.basic.flags = flags
        if not self.api.SetInformationJobObject(self.handle, _EXTENDED_LIMITS, ctypes.byref(limits),
                                                ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())

    def attach(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def freeze_admission(self):
        # A zero active-process limit prevents additional members without ending existing ones.
        self._set_limits(_LIMIT_KILL_ON_JOB_CLOSE | _LIMIT_ACTIVE_PROCESS)

    def member_pids(self):
        """List current process IDs after admission has been frozen."""
        capacity = max(1, self.active_count())
        while True:
            class ProcessIDs(ctypes.Structure):
                _fields_ = [("assigned", wintypes.DWORD), ("listed", wintypes.DWORD),
                            ("pids", ctypes.c_size_t * capacity)]

            members = ProcessIDs()
            if self.api.QueryInformationJobObject(self.handle, _BASIC_PROCESS_ID_LIST, ctypes.byref(members),
                                                  ctypes.sizeof(members), None):
                return members.pids[:members.listed]
            error = ctypes.get_last_error()
            if error != _ERROR_MORE_DATA or members.assigned <= capacity:
                raise ctypes.WinError(error)
            capacity = members.assigned

    def contains(self, process_handle):
        member = wintypes.BOOL()
        if not self.api.IsProcessInJob(process_handle, self.handle, ctypes.byref(member)):
            raise ctypes.WinError(ctypes.get_last_error())
        return bool(member.value)

    def active_count(self):
        counts = _Accounting()
        if not self.api.QueryInformationJobObject(self.handle, _BASIC_ACCOUNTING, ctypes.byref(counts),
                                                  ctypes.sizeof(counts), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return counts.active

    def terminate(self):
        if not self.api.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def stop(self, deadline):
        self.terminate()
        while self.active_count():
            if time.monotonic() >= deadline:
                raise TimeoutError("Timed out reaping diagnostic workers.")
            time.sleep(.005)

    def close(self):
        if self.handle:
            if not self.api.CloseHandle(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None
