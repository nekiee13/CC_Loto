"""Preserve the runner's POSIX session and SIGTERM behavior."""

import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from dynamix.webapp import runner


class TestPosixStopPolicy(unittest.TestCase):
    def test_group_signal_and_direct_fallback(self):
        for error in (None, PermissionError("injected group denial")):
            with self.subTest(error=error):
                process = Mock(pid=42)
                process.poll.return_value = None
                logfile = Mock()
                job = runner.Job(process, Path("job.log"), [], logfile)
                with patch.object(runner.os, "name", "posix"), \
                     patch.object(runner.os, "getpgid", return_value=43, create=True) as group, \
                     patch.object(runner.os, "killpg", side_effect=error, create=True) as send:
                    self.assertIsNone(runner.stop_job(job))
                group.assert_called_once_with(42)
                send.assert_called_once_with(43, signal.SIGTERM)
                if error is None:
                    process.terminate.assert_not_called()
                else:
                    process.terminate.assert_called_once_with()
                logfile.close.assert_called_once_with()


_ACTOR = """
import os, subprocess, sys, time
from pathlib import Path
role = sys.argv[1]
if role == 'worker':
    subprocess.Popen([sys.executable, '-B', __file__, 'child'])
temporary = Path(role + '.tmp')
temporary.write_text(f'{os.getpid()} {os.getpgrp()} {os.getsid(0)}', encoding='utf-8')
temporary.replace(Path(role + '.ready'))
until = time.monotonic() + 30
with Path(role + '.heartbeat').open('wb', buffering=0) as ticks:
    while time.monotonic() < until:
        ticks.write(b'+')
        time.sleep(.025)
"""


@unittest.skipUnless(sys.platform == "linux" and hasattr(os, "pidfd_open"), "requires Linux pidfds")
class TestNativePosixRunner(unittest.TestCase):
    def test_session_sigterm_reaches_the_process_group_only(self):
        with tempfile.TemporaryDirectory(prefix="dynamix-u11-posix-") as temp:
            work = Path(temp)
            script = work / "synthetic_worker.py"
            script.write_text(_ACTOR, encoding="utf-8")
            command = [sys.executable, "-B", str(script)]
            job = runner.start_job([*command, "worker"], work / "job.log", cwd=work)
            sentinel = subprocess.Popen([*command, "sentinel"], cwd=work)
            handles = {}

            def wait_for(predicate):
                until = time.monotonic() + 10
                while time.monotonic() < until:
                    if predicate():
                        return
                    time.sleep(.015)
                self.fail("Timed out waiting for fixture state")

            def exited(role):
                return bool(select.select([handles[role]], [], [], 0)[0])

            try:
                for role in ("worker", "child", "sentinel"):
                    ready = work / (role + ".ready")
                    wait_for(ready.exists)
                    pid, group, session = map(int, ready.read_text(encoding="utf-8").split())
                    handles[role] = os.pidfd_open(pid)
                    if role == "sentinel":
                        self.assertEqual(pid, sentinel.pid)
                        self.assertNotEqual(group, job.proc.pid)
                    else:
                        self.assertEqual(group, job.proc.pid)
                        self.assertEqual(session, job.proc.pid)
                paths = [work / (role + ".heartbeat") for role in handles]
                wait_for(lambda: all(path.exists() and path.stat().st_size for path in paths))
                before = [path.stat().st_size for path in paths]
                wait_for(lambda: all(path.stat().st_size > size for path, size in zip(paths, before)))
                self.assertTrue(all(not exited(role) for role in handles))

                runner.stop_job(job)
                wait_for(lambda: exited("worker") and exited("child"))
                self.assertFalse(exited("sentinel"))
                self.assertEqual(runner.returncode(job), -signal.SIGTERM)
                self.assertIsNone(job._logfile)
                (work / "job.log").rename(work / "renamed.log")
            finally:
                # Cleanup follows the independent observations and addresses fixture processes only.
                if job.proc.poll() is None:
                    os.killpg(job.proc.pid, signal.SIGKILL)
                if "child" in handles and not exited("child"):
                    signal.pidfd_send_signal(handles["child"], signal.SIGKILL)
                job.proc.wait(timeout=5)
                runner.returncode(job)
                sentinel.terminate()
                sentinel.wait(timeout=5)
                for fd in handles.values():
                    os.close(fd)
