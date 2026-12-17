"""Native Windows Stop witnesses based on live process identities and handle waits."""

import gc
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from dynamix.webapp import runner

if os.name == "nt":
    import _winapi
    import ctypes
    from ctypes import wintypes
    from dynamix.health_windows import WorkerJob, _ExtendedLimits
    from dynamix.webapp import windows_runner

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)]
    kernel.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]


def _until(predicate, seconds=15):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.015)
    raise AssertionError(f"Timed out after {seconds}s waiting for {predicate!r}")


def _creation(handle):
    times = (wintypes.FILETIME * 4)()
    if not kernel.GetProcessTimes(handle, *(ctypes.byref(stamp) for stamp in times)):
        raise ctypes.WinError(ctypes.get_last_error())
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


def _read_marker(marker, seconds=15):
    def read():
        try:
            return json.loads(marker.read_text(encoding="utf-8"))
        except (FileNotFoundError, PermissionError):
            # Windows can expose the new name before releasing the rename handle.
            return None

    return _until(read, seconds)


def _command(kind, work, mode="immediate"):
    return [sys.executable, "-B", str(Path(__file__).resolve()), "--u11-actor", kind, str(work), mode]


def _ready(role, work):
    _write_marker(work / f"{role}.json", [os.getpid(), _creation(kernel.GetCurrentProcess())])


def _write_marker(marker, value):
    temp = marker.with_suffix(".tmp")
    temp.write_text(json.dumps(value), encoding="utf-8")
    temp.replace(marker)


def _actor(role, work, mode):
    if role == "limited-holder":
        try:
            child = runner.start_job(_command("worker", work), work / "refused.log", cwd=work)
        except OSError as exc:
            (work / "rejection.txt").write_text(str(exc), encoding="utf-8")
            return
        runner.stop_job(child)
        raise AssertionError("Restricted Windows job allowed a child process")

    if role == "holder":
        tree = work / "tree"
        tree.mkdir()
        job = runner.start_job(_command("worker", tree), tree / "job.log", cwd=tree)
        del job  # Simulate Streamlit discarding a disconnected session's job reference.
        gc.collect()
        _ready(role, work)
        _until(lambda: (work / "finish").exists(), 30)
        return

    if role == "admission-probe":
        _ready(role, work)
        _until(lambda: (work / "spawn").exists())
        try:
            with subprocess.Popen([sys.executable, "-B", "-c", "pass"], stdin=subprocess.DEVNULL) as child:
                child.wait(timeout=10)
        except OSError as exc:
            _write_marker(work / "spawn-result.json", ["refused", exc.winerror])
        else:
            _write_marker(work / "spawn-result.json", ["started", None])
        _until(lambda: (work / "finish").exists(), 30)
        return

    if role == "child" or role == "grandchild":
        signal.signal(signal.SIGBREAK, signal.SIG_IGN)
    _ready(role, work)
    if role == "child" and mode == "delayed":
        _until(lambda: (work / "spawn").exists())
    if role in {"worker", "child"}:
        next_role = "child" if role == "worker" else "grandchild"
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if next_role == "grandchild" else 0
        subprocess.Popen(_command(next_role, work, mode), stdin=subprocess.DEVNULL, creationflags=flags)
    if role == "worker" and mode == "early":
        return

    end = time.monotonic() + 30
    with (work / f"{role}.heartbeat").open("wb", buffering=0) as ticks:
        while time.monotonic() < end and not (work / "finish").exists():
            ticks.write(b"+")
            time.sleep(.03)


def _exited(handle, milliseconds=0):
    return _winapi.WaitForSingleObject(handle, milliseconds) == _winapi.WAIT_OBJECT_0


@unittest.skipUnless(os.name == "nt", "requires native Windows process handles")
class TestWindowsJobTree(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-u11-")))
        self.work = self.root / "job"
        self.work.mkdir()
        self.log = self.work / "job.log"
        self.handles = []
        self.jobs = []
        self.addCleanup(self._reap_fixture)

    def _reap_fixture(self):
        for job in self.jobs:
            runner.stop_job(job)
            if job._logfile is not None:
                job._logfile.close()
        for handle in self.handles:
            try:
                if not _exited(handle):
                    # The verified fixture process can exit concurrently with cleanup.
                    try:
                        _winapi.TerminateProcess(handle, 99)
                    except PermissionError:
                        pass
                    self.assertTrue(_exited(handle, 5000))
            finally:
                _winapi.CloseHandle(handle)

    def _start(self, cmd, log=None, cwd=None):
        job = runner.start_job(cmd, log or self.log, cwd=cwd or self.work)
        self.jobs.append(job)
        return job

    def _handle(self, role, work=None):
        marker = (work or self.work) / f"{role}.json"
        pid, stamp = _read_marker(marker)
        handle = _winapi.OpenProcess(0x00101001, False, pid)  # Wait, query, fixture-only cleanup.
        if _creation(handle) != stamp:
            _winapi.CloseHandle(handle)
            self.fail(f"Process identity changed for {role}")
        self.handles.append(handle)
        return handle

    def _heartbeat(self, roles, work=None):
        paths = [(work or self.work) / f"{role}.heartbeat" for role in roles]
        _until(lambda: all(path.exists() and path.stat().st_size for path in paths))
        sizes = [path.stat().st_size for path in paths]
        _until(lambda: all(path.stat().st_size > size for path, size in zip(paths, sizes)))

    def _tree(self, mode="immediate"):
        job = self._start(_command("worker", self.work, mode))
        roles = ["worker", "child", "grandchild"]
        if mode == "delayed":
            _until((self.work / "child.json").exists)
            self.assertFalse((self.work / "grandchild.json").exists())
            (self.work / "spawn").touch()
        if mode == "early":
            self.assertEqual(job.proc.wait(15), 0)
            roles.remove("worker")
        handles = [self._handle(role) for role in roles]
        self._heartbeat(roles)
        self.assertTrue(all(not _exited(handle) for handle in handles))
        self.assertTrue(runner.is_running(job))
        return job, handles

    def _confirm_stop(self, job, handles):
        started = time.monotonic()
        self.assertEqual(runner.stop_job(job).status, "stopped")
        self.assertTrue(all(_exited(handle) for handle in handles), "Stop left an owned process alive")
        elapsed = time.monotonic() - started
        self.assertLessEqual(elapsed, runner.WINDOWS_STOP_TIMEOUT)
        print(f"Windows Stop confirmed {len(handles)} worker handles in {elapsed:.3f}s: {self._testMethodName}",
              flush=True)
        self.assertEqual(runner.job_view(job)["state"], "stopped")
        self.log.rename(self.work / "renamed.log")
        self.work.rename(self.root / "renamed-job")
        self.assertEqual(runner.stop_job(job).status, "stopped")

    def test_immediate_tree_ignores_console_break_and_preserves_sentinel(self):
        sentinel_dir = self.root / "unrelated"
        sentinel_dir.mkdir()
        with subprocess.Popen(_command("sentinel", sentinel_dir), stdin=subprocess.DEVNULL) as sentinel:
            try:
                sentinel_handle = self._handle("sentinel", sentinel_dir)
                self._heartbeat(["sentinel"], sentinel_dir)
                job, handles = self._tree()
                self._confirm_stop(job, handles)
                self.assertFalse(_exited(sentinel_handle), "Stop ended the unrelated sentinel")
                self._heartbeat(["sentinel"], sentinel_dir)
            finally:
                (sentinel_dir / "finish").touch()
                sentinel.wait(timeout=10)

    def test_delayed_descendant(self):
        self._confirm_stop(*self._tree("delayed"))

    def test_parent_exit_leaves_the_tree_stoppable(self):
        self._confirm_stop(*self._tree("early"))

    def test_repeated_stop_does_not_affect_a_new_job(self):
        old, handles = self._tree()
        self._confirm_stop(old, handles)
        newer = self.root / "newer"
        newer.mkdir()
        new = self._start(_command("sentinel", newer), newer / "job.log", newer)
        witness = self._handle("sentinel", newer)
        self._heartbeat(["sentinel"], newer)
        self.assertEqual(runner.stop_job(old).status, "stopped")
        self.assertFalse(_exited(witness))
        self._heartbeat(["sentinel"], newer)
        self.assertEqual(runner.stop_job(new).status, "stopped")
        self.assertTrue(_exited(witness))

    def test_termination_error_keeps_owned_running_job_and_can_retry(self):
        job, handles = self._tree()
        with patch.object(job.proc._job, "terminate", side_effect=PermissionError("injected termination failure")):
            stop = runner.stop_job(job)
            self.assertEqual(stop.status, "unconfirmed")
            self.assertIn("injected termination failure", stop.reason)
            self.assertTrue(runner.is_running(job))
            self.assertEqual(runner.job_view(job, stopped=True)["state"], "stop_unconfirmed")
            self.assertTrue(all(not _exited(handle) for handle in handles))
        self._confirm_stop(job, handles)

    def test_stop_freezes_admission_before_terminating(self):
        job = self._start(_command("admission-probe", self.work))
        witness = self._handle("admission-probe")
        self.assertFalse(_exited(witness))
        terminate = job.proc._job.terminate

        def attempt_spawn_before_termination():
            (self.work / "spawn").touch()
            result = _read_marker(self.work / "spawn-result.json", seconds=4)
            self.assertEqual(result, ["refused", 1816])  # ERROR_NOT_ENOUGH_QUOTA
            self.assertFalse(_exited(witness), "The parent must remain alive while admission is frozen")
            terminate()

        with patch.object(job.proc._job, "terminate", side_effect=attempt_spawn_before_termination):
            self._confirm_stop(job, [witness])

    def test_stop_does_not_capture_a_pid_outside_the_job(self):
        sentinel_dir = self.root / "unrelated"
        sentinel_dir.mkdir()
        with subprocess.Popen(_command("sentinel", sentinel_dir), stdin=subprocess.DEVNULL) as sentinel:
            try:
                sentinel_handle = self._handle("sentinel", sentinel_dir)
                self._heartbeat(["sentinel"], sentinel_dir)
                job, handles = self._tree()
                native_members = job.proc._job.member_pids
                # Simulate one stale process-list entry whose PID now belongs to the sentinel.
                stale_snapshot = [[*native_members(), sentinel.pid]]

                def list_members():
                    return stale_snapshot.pop() if stale_snapshot else native_members()

                with patch.object(job.proc._job, "member_pids", side_effect=list_members):
                    self._confirm_stop(job, handles)
                self.assertFalse(_exited(sentinel_handle), "Stop ended the unrelated sentinel")
                self._heartbeat(["sentinel"], sentinel_dir)
            finally:
                (sentinel_dir / "finish").touch()
                sentinel.wait(timeout=10)

    def test_admission_freeze_preserves_kill_on_close_after_denied_stop(self):
        job, handles = self._tree()
        native_job = job.proc._job
        with patch.object(native_job, "terminate", side_effect=PermissionError("injected termination failure")):
            self.assertEqual(runner.stop_job(job).status, "unconfirmed")
            limits = _ExtendedLimits()
            self.assertTrue(native_job.api.QueryInformationJobObject(native_job.handle, 9, ctypes.byref(limits),
                                                                     ctypes.sizeof(limits), None))
            self.assertEqual(limits.basic.flags & 0x2008, 0x2008)  # Kill-on-close and active-process limit.
            self.assertEqual(limits.basic.active_process_limit, 0)
            self.assertTrue(all(not _exited(handle) for handle in handles))
        self._confirm_stop(job, handles)

    def test_denied_stop_followed_by_natural_exit_is_already_finished(self):
        job, handles = self._tree()
        with patch.object(job.proc._job, "terminate", side_effect=PermissionError("injected termination failure")):
            self.assertEqual(runner.stop_job(job).status, "unconfirmed")
            self.assertTrue(all(not _exited(handle) for handle in handles))

        (self.work / "finish").touch()
        self.assertEqual(job.proc.wait(15), 0)
        _until(lambda: all(_exited(handle) for handle in handles))
        # A Windows venv can leave its redirector processes briefly in the job.
        _until(lambda: runner.returncode(job) == 0)
        self.assertEqual(runner.job_view(job, stopped=True)["state"], "stop_unconfirmed")
        self.assertEqual(runner.stop_job(job).status, "already_finished")
        self.assertEqual(runner.job_view(job, stopped=True)["state"], "done")
        self.log.rename(self.work / "renamed.log")

    def test_zero_accounting_does_not_replace_handle_confirmation(self):
        job, handles = self._tree()
        native_wait = windows_runner._signaled
        with patch.object(job.proc._job, "terminate", wraps=job.proc._job.terminate) as terminate, \
             patch.object(windows_runner, "_signaled", side_effect=lambda h, ms=0: not ms and native_wait(h)), \
             patch.object(job.proc._job, "active_count", return_value=0):
            stop = runner.stop_job(job)
            self.assertEqual(stop.status, "unconfirmed")
            self.assertIn("waiting", stop.reason)
            self.assertNotEqual(runner.job_view(job, stopped=True)["state"], "stopped")
            terminate.assert_called_once_with()
        self._confirm_stop(job, handles)

    def test_launch_and_containment_failures_release_the_log(self):
        with self.assertRaises(OSError):
            self._start([str(self.work / "missing.exe")])
        self.log.rename(self.work / "missing.log")

        class InvalidJob:
            handle = -1

            def close(self):
                pass

        with patch.object(windows_runner, "WorkerJob", InvalidJob), self.assertRaises(OSError):
            self._start(_command("worker", self.work))
        self.assertFalse((self.work / "worker.json").exists())
        self.log.rename(self.work / "refused.log")
        self.work.rename(self.root / "renamed-job")

    def test_outer_job_limit_fails_safely_before_any_command_runs(self):
        outer_job = WorkerJob()
        self.addCleanup(outer_job.close)
        limits = _ExtendedLimits()
        limits.basic.flags = 0x2008  # Kill-on-close plus active-process limit.
        limits.basic.active_process_limit = 1
        self.assertTrue(outer_job.api.SetInformationJobObject(outer_job.handle, 9, ctypes.byref(limits),
                                                             ctypes.sizeof(limits)))
        # A standard venv's redirector would use the single process slot before the test starts.
        holder = _command("limited-holder", self.work)
        holder[0] = sys._base_executable
        source = str(Path(runner.__file__).resolve().parents[2])
        pythonpath = os.pathsep.join(filter(None, (source, os.environ.get("PYTHONPATH"))))
        with patch.dict(os.environ, PYTHONPATH=pythonpath), self.log.open("w", encoding="utf-8") as log:
            info = windows_runner._create_in_job(holder, str(self.work), log, outer_job)
        self.addCleanup(_winapi.CloseHandle, info.process)
        self.assertTrue(_exited(info.process, 10000))
        self.assertEqual(_winapi.GetExitCodeProcess(info.process), 0, self.log.read_text(encoding="utf-8"))
        self.assertIn("owned Windows Job Object", (self.work / "rejection.txt").read_text(encoding="utf-8"))
        self.assertFalse((self.work / "worker.json").exists())
        (self.work / "refused.log").rename(self.work / "renamed.log")
        in_outer = wintypes.BOOL()
        self.assertTrue(kernel.IsProcessInJob(kernel.GetCurrentProcess(), None, ctypes.byref(in_outer)))
        print(f"Windows controller already in Job Object: {bool(in_outer.value)}", flush=True)

    def test_natural_completion_and_failed_exit(self):
        for code in (0, 7):
            with self.subTest(code=code):
                job = self._start([sys.executable, "-B", "-c", f"print('complete'); raise SystemExit({code})"])
                self.assertEqual(job.proc.wait(15), code)
                _until(lambda: runner.returncode(job) is not None, seconds=5)
                self.assertEqual(runner.returncode(job), code)
                self.assertEqual(runner.stop_job(job).status, "already_finished")
                self.assertEqual(runner.job_view(job)["state"], "done" if code == 0 else "failed")
                self.log.rename(self.work / f"exit-{code}.log")

    def test_natural_tree_completion_is_not_cancellation(self):
        job, handles = self._tree()
        (self.work / "finish").touch()
        self.assertEqual(job.proc.wait(15), 0)
        _until(lambda: all(_exited(handle) for handle in handles))
        # A Windows venv can leave its redirector processes briefly in the job.
        _until(lambda: runner.returncode(job) == 0)
        self.assertEqual(runner.returncode(job), 0)
        self.assertEqual(runner.stop_job(job).status, "already_finished")
        self.assertEqual(runner.job_view(job)["state"], "done")
        self.log.rename(self.work / "renamed.log")

    def test_server_exit_kills_a_tree_after_losing_the_session_reference(self):
        with subprocess.Popen(_command("holder", self.work), stdin=subprocess.DEVNULL) as server:
            holder = None
            try:
                holder = self._handle("holder")
                tree = self.work / "tree"
                roles = ["worker", "child", "grandchild"]
                handles = [self._handle(role, tree) for role in roles]
                self._heartbeat(roles, tree)
                self.assertTrue(all(not _exited(handle) for handle in handles))
                _winapi.TerminateProcess(holder, 1)
                self.assertTrue(_exited(holder, 5000))
                deadline = time.monotonic() + 5
                for handle in handles:
                    self.assertTrue(_exited(handle, max(0, int((deadline - time.monotonic()) * 1000))))
                (tree / "job.log").rename(tree / "renamed.log")
            finally:
                if holder is None or not _exited(holder):
                    (self.work / "finish").touch()
                    server.terminate()
                server.wait(timeout=10)

    def test_rapid_stop_cycles_release_handles(self):
        def count_handles():
            count = wintypes.DWORD()
            self.assertTrue(kernel.GetProcessHandleCount(kernel.GetCurrentProcess(), ctypes.byref(count)))
            return count.value

        def cycle():
            job = self._start([sys.executable, "-B", "-c", "import time; time.sleep(20)"])
            self.assertEqual(runner.stop_job(job).status, "stopped")
            self.log.unlink()
            self.jobs.remove(job)  # Like Clear output, discard the already-closed job.

        def reapers_finished():
            return not any(thread.name.startswith("dynamix-job-") for thread in threading.enumerate())

        cycle()  # Warm up Python's thread bookkeeping before measuring.
        _until(reapers_finished, 5)
        gc.collect()
        baseline = count_handles()
        for _ in range(12):
            cycle()
        _until(reapers_finished, 5)
        gc.collect()
        _until(lambda: count_handles() <= baseline, 5)
        self.work.rename(self.root / "renamed-job")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--u11-actor"]:
        _actor(sys.argv[2], Path(sys.argv[3]), sys.argv[4])
    else:
        unittest.main()
