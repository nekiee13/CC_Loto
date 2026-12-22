import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from dynamix import run_audit
from dynamix.webapp import runner


class AuditStop(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.root)}))

    def test_gui_reserves_attempts_at_the_commands_output_root(self):
        cwd = self.root / "working-directory"
        self.assertEqual(runner._audit_launch(runner.build_command("optimize"), cwd)["audit_root"], cwd / "Output")
        self.assertEqual(runner._audit_launch(runner.build_command("train_full"), cwd)["audit_root"], self.root)
        self.assertEqual(runner._audit_launch(runner.build_command("forecast"), cwd), {})

    def test_child_environments_and_confirmed_owned_stop(self):
        script = """
from dynamix.run_audit import audit_attempt
import time
with audit_attempt('stat', {}, interrupt_exit=130):
    time.sleep(60)
"""
        jobs = []
        parent_value = os.environ.get(run_audit.ATTEMPT_ENV)
        checkout = Path(__file__).resolve().parents[2]
        env = {"PYTHONPATH": os.pathsep.join(map(str, (checkout / "src", checkout)))}
        with patch.dict(os.environ, env), patch.object(runner, "_audit_launch") as reserve:
            reserve.side_effect = lambda cmd, cwd: dict(
                audit_attempt_id=run_audit.new_attempt_id(), audit_root=self.root, launched=time.monotonic(),
            )
            for index in range(2):
                job = runner.start_job([sys.executable, "-c", script], self.root / f"child-{index}.log", cwd=self.root)
                jobs.append(job)
                self.addCleanup(runner.stop_job, job)
        self.assertEqual(os.environ.get(run_audit.ATTEMPT_ENV), parent_value)
        paths = [self.root / "Audits" / job.audit_attempt_id / "audit.json" for job in jobs]
        self.assertNotEqual(*paths)
        deadline = time.monotonic() + 30
        while not all(path.exists() for path in paths) and time.monotonic() < deadline:
            time.sleep(.025)
        self.assertTrue(all(path.exists() for path in paths))
        for job, path in zip(jobs, paths):
            record = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(record["attempt_id"], job.audit_attempt_id)
            self.assertEqual(record["status"], "running")
        runner.stop_job(jobs[0])
        self.assertEqual(json.loads(paths[0].read_text(encoding="utf-8"))["status"], "stopped")
        self.assertEqual(json.loads(paths[1].read_text(encoding="utf-8"))["status"], "running")
        before = paths[0].read_bytes()
        runner.stop_job(jobs[0])
        self.assertEqual(paths[0].read_bytes(), before)

    def test_unconfirmed_or_natural_exit_cannot_finalize_running_evidence(self):
        with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as attempt:
            job = runner.Job(Mock(), self.root / "log", [], _windows=True,
                             audit_attempt_id=attempt.path.parent.name, audit_root=self.root)
            before = attempt.path.read_bytes()
            job.proc.stop.side_effect = OSError("unconfirmed")
            self.assertEqual(runner.stop_job(job).status, "unconfirmed")
            self.assertEqual(attempt.path.read_bytes(), before)
            job.proc.stop.side_effect = None
            job.proc.stop.return_value = False
            self.assertEqual(runner.stop_job(job).status, "already_finished")
            self.assertEqual(attempt.path.read_bytes(), before)
