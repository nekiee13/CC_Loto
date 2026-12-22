import io
import json
import os
from contextlib import redirect_stderr
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from dynamix import run_audit
from dynamix.webapp import runner
from tests._util import chdir


class AuditLifecycle(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(chdir(self.root))
        self.enterContext(patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.root)}))
        self.enterContext(patch.object(run_audit, "_installation", return_value={}))
        self.enterContext(patch.object(run_audit, "git_sha", return_value="unknown"))

    def read(self, attempt):
        return json.loads(attempt.path.read_text(encoding="utf-8"))

    def test_initial_and_graceful_interrupt(self):
        interrupt = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt) as caught:
            with run_audit.audit_attempt("optimize", {}, interrupt_exit=130) as attempt:
                self.assertEqual(self.read(attempt)["status"], "running")
                self.assertIsNone(self.read(attempt)["warning_count"])
                raise interrupt
        self.assertIs(caught.exception, interrupt)
        terminal = self.read(attempt)
        self.assertEqual((terminal["status"], terminal["exit_code"]), ("failed", 130))
        self.assertEqual(terminal["failure"]["category"], "interrupted")

    def test_health_and_writer_faults_preserve_the_originating_error(self):
        failure = ValueError("draw-value-sentinel")
        diagnostic = io.StringIO()
        with (
            patch.object(run_audit, "_installation", side_effect=ValueError("health-secret-sentinel")),
            patch.object(run_audit, "write_atomic_text", side_effect=OSError("path-secret-sentinel")),
            redirect_stderr(diagnostic),
        ):
            with self.assertRaises(ValueError) as caught:
                with run_audit.audit_attempt("stat", {}, interrupt_exit=130):
                    raise failure
        self.assertIs(caught.exception, failure)
        self.assertEqual(len(diagnostic.getvalue().splitlines()), 3)
        self.assertNotIn("sentinel", diagnostic.getvalue())

    def test_failed_terminal_replacement_leaves_initial_record(self):
        with redirect_stderr(io.StringIO()):
            with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as attempt:
                original = attempt.path.read_bytes()
                self.enterContext(patch.object(run_audit, "write_atomic_text", side_effect=PermissionError()))
        self.assertEqual(attempt.path.read_bytes(), original)

    def test_retry_and_hard_kill_keep_distinct_attempts(self):
        script = """
from dynamix.run_audit import audit_attempt
import time
with audit_attempt('stat', {}, interrupt_exit=130):
    time.sleep(60)
"""
        checkout = Path(__file__).resolve().parents[2]
        env = {"PYTHONPATH": os.pathsep.join(map(str, (checkout / "src", checkout)))}
        with patch.dict(os.environ, env):
            job = runner.start_job([sys.executable, "-c", script], self.root / "child.log", cwd=self.root)
        try:
            deadline = time.monotonic() + 15
            while not (paths := list(self.root.glob("Audits/*/audit.json"))):
                if runner.returncode(job) is not None or time.monotonic() >= deadline:
                    self.fail("Child did not publish its initial audit")
                time.sleep(.025)
            original, = paths
            with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as retry:
                self.assertNotEqual(original, retry.path)
                # The Windows Python launcher may have a separate interpreter descendant.
                # Terminate the owned tree without promoting the audit through Stop.
                if os.name == "nt":
                    self.assertTrue(job.proc.stop(10))
                else:
                    job.proc.kill()
                self.assertNotEqual(job.proc.wait(timeout=15), 0)
        finally:
            runner.stop_job(job)
        self.assertEqual(json.loads(original.read_text(encoding="utf-8"))["status"], "running")
        self.assertEqual(self.read(retry)["status"], "success")
