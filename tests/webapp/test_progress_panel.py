"""Exercise the actual Streamlit progress panel with a live emitter and fold log."""

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dynamix.progress import format_progress
from dynamix.webapp import runner


_REPO = Path(__file__).resolve().parents[2]
_PANEL = """
from dynamix.webapp.app import render_job_panel
render_job_panel(key="witness", start_label="Start", action="optimize")
"""
_EMITTER = """
from pathlib import Path
import sys
import time
from dynamix.progress import emit_progress

def await_gate(name):
    gate = Path(name)
    deadline = time.monotonic() + 60
    while not gate.exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("progress test gate timed out")
        time.sleep(0.02)

emit_progress("opt-greedy", 1, 4, 3661.875)
await_gate(sys.argv[1])
emit_progress("opt-bandit", 2, 2)
await_gate(sys.argv[2])
sys.exit(7)
"""


class ProgressPanelTests(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as error:
            if error.name != "streamlit":
                raise
            self.skipTest("Streamlit GUI extra absent")
        self.panel = AppTest.from_string(_PANEL, default_timeout=45)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-progress-panel-")))

    def _render_progress(self, expected, label):
        self.panel.run()
        self.assertFalse(self.panel.exception)
        bar, = self.panel.get("progress")
        self.assertEqual(bar.proto.value, expected)
        self.assertIn(label, bar.proto.text)
        return bar.proto.text

    def _await(self, predicate):
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail("Timed out waiting for the progress fixture")

    def test_running_child_changes_stage_clears_eta_and_can_fail_at_full_count(self):
        advance = self.root / "advance"
        finish = self.root / "finish"
        cmd = [sys.executable, "-c", _EMITTER, str(advance), str(finish)]
        env = os.pathsep.join(map(str, (_REPO / "src", _REPO)))
        with patch.dict(os.environ, {"PYTHONPATH": env}):
            job = runner.start_job(cmd, self.root / "child.log", cwd=self.root)
        self.addCleanup(runner.stop_job, job)
        self.panel.session_state["job_witness"] = job

        self._await(lambda: runner.job_view(job)["progress"] == (1, 4))
        self.assertTrue(runner.is_running(job))
        self._render_progress(25, "step 1/4  ·  eta 1:01:01")
        self.assertEqual(runner.job_view(job)["text"], "")

        advance.touch()
        self._await(lambda: runner.job_view(job)["progress"] == (2, 2))
        self.assertTrue(runner.is_running(job))
        self.assertNotIn("eta", self._render_progress(100, "step 2/2"))

        finish.touch()
        self._await(lambda: runner.returncode(job) is not None)
        self.panel.run()
        self.assertFalse(self.panel.exception)
        self.assertEqual(runner.returncode(job), 7)
        self.assertTrue(any("Failed (exit code 7)" in error.value for error in self.panel.error))
        self.assertFalse(self.panel.success)

    def test_structured_fold_progress_keeps_outer_label_outside_displayed_tail(self):
        path = self.root / "fold.log"
        proc = Mock()
        proc.poll.return_value = None
        job = runner.Job(proc, path, ["--validation", "walk-forward"])
        self.panel.session_state["job_witness"] = job
        noise = "".join(f"activity {index}/300\n" for index in range(250))
        path.write_text(format_progress("opt-walk-forward", 0, 4)
                        + format_progress("opt-greedy", 10, 10, 30) + noise, encoding="utf-8")
        self.assertNotIn("eta", self._render_progress(0, "folds completed 0/4"))

        with path.open("a", encoding="utf-8") as stream:
            stream.write(format_progress("opt-walk-forward", 1, 4))
            stream.write(format_progress("opt-greedy", 10, 10, 0) + noise)
        self.assertNotIn("eta", self._render_progress(25, "folds completed 1/4"))
        self.assertEqual(len(runner.job_view(job)["text"].splitlines()), 200)

    def test_progress_projection(self):
        from dynamix.webapp.app import _job_progress_display

        self.assertEqual(_job_progress_display(None, None, folds=False), (0.0, "Working… (starting up)"))
        self.assertEqual(_job_progress_display((0, 0), "0:00", folds=False), (0.0, "Working… (starting up)"))
        self.assertEqual(_job_progress_display((1, 4), "0:00", folds=False), (0.25, "25%  ·  step 1/4  ·  eta 0:00"))
        self.assertEqual(_job_progress_display((0, 4), "0:00", folds=True), (0.0, "0%  ·  folds completed 0/4"))
        legacy = runner.parse_progress("processed 12/8")
        self.assertEqual(_job_progress_display(legacy, None, folds=False), (1.0, "100%  ·  step 12/8"))
