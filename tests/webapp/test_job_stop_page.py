"""Use the real Train and Optimize panels with synthetic Windows jobs."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dynamix.webapp import runner
from tests.webapp.test_windows_runner import _command, _until


_PAGES = """
from types import SimpleNamespace
import streamlit as st
from dynamix.webapp import app

page = st.sidebar.radio("Fixture page", ["Optimize", "Train", "Other"])
if page == "Optimize":
    app.page_optimize(SimpleNamespace(has_training=True))
elif page == "Train":
    app.page_train(SimpleNamespace(has_training=True))
else:
    st.write("Unrelated page")
"""
_TAB_LIFECYCLE = "Closing this tab leaves the run active. Shut down the GUI server to stop its Windows jobs."


@unittest.skipUnless(os.name == "nt", "requires native Windows GUI jobs")
class TestWindowsJobStopPages(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        from dynamix.webapp import app

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-u11-panels-")))
        self.jobs = []
        self.addCleanup(self._reap_jobs)
        self.start = runner.start_job
        self.enterContext(patch.object(app, "_log_dir", return_value=self.root / "logs"))
        self.enterContext(patch.object(runner, "start_job", side_effect=self._synthetic_start))
        self.saved_summary = self.enterContext(patch.object(app.optimize_results, "latest_summary", return_value=None))
        self.saved_walkforward = self.enterContext(patch.object(app.optimize_results, "latest_walkforward",
                                                               return_value=None))
        self.score = self.enterContext(patch.object(app, "_render_latest_scoreboard"))
        self.walkforward = self.enterContext(patch.object(app, "_render_walkforward", wraps=app._render_walkforward))
        self.page = AppTest.from_string(_PAGES, default_timeout=45).run()

    def _reap_jobs(self):
        for job, _ in self.jobs:
            runner.stop_job(job)

    def _synthetic_start(self, cmd, log):
        work = self.root / str(len(self.jobs))
        work.mkdir()
        job = self.start(_command("worker", work), log, cwd=work)
        # Keep the actual GUI invocation metadata while substituting the synthetic executable.
        job.cmd = cmd
        self.jobs.append((job, work))
        return job

    def _click(self, key):
        self.page.button(key=key).click().run()
        self.assertFalse(self.page.exception)

    def _running_tree(self):
        from tests.webapp.test_windows_runner import _creation, _exited, _read_marker
        import _winapi

        job, work = self.jobs[-1]
        handles = []
        for role in ("worker", "child", "grandchild"):
            marker = work / f"{role}.json"
            tick = work / f"{role}.heartbeat"
            _until(lambda: marker.exists() and tick.exists() and tick.stat().st_size)
            pid, created = _read_marker(marker)
            handle = _winapi.OpenProcess(0x00101000, False, pid)
            self.addCleanup(_winapi.CloseHandle, handle)
            self.assertEqual(_creation(handle), created)
            self.assertFalse(_exited(handle))
            handles.append(handle)
        return job, work, handles

    def _assert_stopped(self, handles):
        from tests.webapp.test_windows_runner import _exited

        self.assertTrue(all(_exited(handle) for handle in handles))
        self.assertIn("Stopped. All owned Windows workers have exited.",
                      [warning.value for warning in self.page.warning])
        self.assertNotIn("Done.", [success.value for success in self.page.success])
        self.score.assert_not_called()

    def test_optimize_stop_retries_without_success_then_clears_and_restarts(self):
        self._click("start_optimize")
        job, _, handles = self._running_tree()
        self.page.sidebar.radio[0].set_value("Other").run()
        self.page.sidebar.radio[0].set_value("Optimize").run()
        self.assertIs(self.page.session_state["job_optimize"], job)
        self.assertIn(_TAB_LIFECYCLE, [caption.value for caption in self.page.caption])

        with patch.object(job.proc._job, "terminate", side_effect=PermissionError("synthetic termination fault")):
            self._click("stop_optimize")
            self.assertTrue(runner.is_running(job))
            self.assertIn("Windows did not confirm", self.page.error[0].value)
            self.assertIn("may be unable to start more workers", self.page.error[0].value)
            self.assertIn(_TAB_LIFECYCLE, [caption.value for caption in self.page.caption])
            self.assertNotIn("clear_optimize", [button.key for button in self.page.button])
            self.assertFalse(self.page.warning)
            self.score.assert_not_called()
        self._click("retry_stop_optimize")
        self._assert_stopped(handles)

        # A saved result is available after Clear output under its history label.
        self.saved_summary.return_value = self.root / "older-summary.json"
        self._click("clear_optimize")
        self.score.assert_called_once_with(saved=True)
        self.saved_summary.return_value = None
        self.score.reset_mock()
        self._click("start_optimize")
        _, _, next_handles = self._running_tree()
        self._click("stop_optimize")
        self._assert_stopped(next_handles)

    def test_previous_jobs_queued_stop_cannot_stop_current_job(self):
        from tests.webapp.test_windows_runner import _exited

        self._click("start_optimize")
        previous, _, previous_handles = self._running_tree()
        self._click("stop_optimize")
        self._assert_stopped(previous_handles)
        self._click("clear_optimize")
        self._click("start_optimize")
        current, _, current_handles = self._running_tree()

        self.page.session_state["stop_request_optimize"] = previous
        self.page.run()
        self.assertFalse(self.page.exception)
        self.assertIsNone(current.stop_result)
        self.assertTrue(runner.is_running(current))
        self.assertTrue(all(not _exited(handle) for handle in current_handles))
        self._click("stop_optimize")
        self._assert_stopped(current_handles)

    def _finish_after_switching_validation(self, from_validation, to_validation):
        from tests.webapp.test_windows_runner import _exited

        self.page.selectbox[1].set_value(from_validation).run()
        self._click("start_optimize")
        job, work, handles = self._running_tree()
        self.assertEqual("walk-forward" in job.cmd, from_validation == "walk-forward")
        self.page.selectbox[1].set_value(to_validation).run()
        self.assertTrue(runner.is_running(job))
        (work / "finish").touch()
        _until(lambda: all(_exited(handle) for handle in handles))
        _until(lambda: runner.returncode(job) == 0)
        self.page.run()
        self.assertFalse(self.page.exception)
        self.assertIn("Done.", [success.value for success in self.page.success])

    def test_single_split_success_uses_original_validation_when_widget_changes(self):
        self._finish_after_switching_validation("single-split", "walk-forward")
        self.score.assert_called_once_with()

    def test_walkforward_success_uses_original_validation_when_widget_changes(self):
        self._finish_after_switching_validation("walk-forward", "single-split")
        self.score.assert_not_called()

    def test_training_full_and_incremental_stop_use_the_real_panels(self):
        self.page.sidebar.radio[0].set_value("Train").run()
        self.page.checkbox(key="confirm_train_full").check().run()
        self._click("start_train_full")
        _, _, full_handles = self._running_tree()
        self._click("stop_train_full")
        self._assert_stopped(full_handles)
        self._click("clear_train_full")
        self._click("start_train_inc")
        _, _, incremental_handles = self._running_tree()
        self._click("stop_train_inc")
        self._assert_stopped(incremental_handles)

    def test_natural_completion_racing_stop_has_no_success_callback(self):
        self._click("start_optimize")
        job, work, handles = self._running_tree()
        stop = runner.stop_job

        def finish_before_stop(active):
            (work / "finish").touch()
            _until(lambda: runner.returncode(active) == 0)
            return stop(active)

        with patch.object(runner, "stop_job", side_effect=finish_before_stop):
            self._click("stop_optimize")
        self.assertEqual(job.stop_result.status, "already_finished")
        self.assertIn("This run had already finished when Stop was pressed.",
                      [info.value for info in self.page.info])
        self.assertFalse(self.page.success)
        self.score.assert_not_called()
        from tests.webapp.test_windows_runner import _exited

        self.assertTrue(all(_exited(handle) for handle in handles))

    def test_finished_between_stop_button_render_and_click_is_not_a_success_callback(self):
        self._click("start_optimize")
        job, work, handles = self._running_tree()
        stop = self.page.button(key="stop_optimize")

        # Keep the existing Stop widget visible while every worker exits naturally.
        from tests.webapp.test_windows_runner import _exited

        (work / "finish").touch()
        _until(lambda: all(_exited(handle) for handle in handles))
        _until(lambda: runner.returncode(job) == 0)
        stop.click().run()
        self.assertFalse(self.page.exception)
        self.assertIn("This run had already finished when Stop was pressed.",
                      [info.value for info in self.page.info])
        self.assertFalse(self.page.success)
        self.score.assert_not_called()

    def test_startup_error_is_visible_and_retryable(self):
        with patch.object(runner, "start_job", side_effect=OSError("synthetic containment rejection")):
            self._click("start_optimize")
        self.assertIn("synthetic containment rejection", self.page.error[0].value)
        self.assertNotIn("job_optimize", self.page.session_state)
        self._click("start_optimize")
        _, _, handles = self._running_tree()
        self._click("stop_optimize")
        self.assertFalse(self.page.error)
        self._assert_stopped(handles)

    def test_walkforward_stop_does_not_make_saved_report_the_job_result(self):
        self.page.selectbox[1].set_value("walk-forward").run()
        self._click("start_optimize")
        job, _, handles = self._running_tree()
        self.assertIn("walk-forward", job.cmd)
        previous = self.root / "walkforward_summary_older.json"
        previous.write_text(json.dumps({
            "rows": [{"fold": 1, "strategy": "greedy", "edge_eur": 2, "verdict": "UNCERTAIN"}],
            "aggregates": [{"strategy": "greedy", "mean_edge_eur": 2}],
        }), encoding="utf-8")
        previous.with_suffix(".csv").write_text("fold,strategy,edge_eur\n1,greedy,2\n", encoding="utf-8")
        self.saved_walkforward.return_value = previous
        self._click("stop_optimize")
        self._assert_stopped(handles)
        self.walkforward.assert_called_with(previous)
        self.assertIn("Latest saved walk-forward report.", [caption.value for caption in self.page.caption])
