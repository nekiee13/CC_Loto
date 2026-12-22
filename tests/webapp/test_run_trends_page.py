import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dynamix import run_trends
from dynamix.webapp import audit_results, runner


def _reports_section(root):
    from pathlib import Path

    from dynamix.webapp import audit_results, trend_page

    cwd = Path(root)
    history, _ = audit_results.read_history(cwd)
    trend_page.render_runtime_trends(cwd, audit_results.latest_attempts(history))


class RuntimeTrendPageTests(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = root / "stat-output"
        self.root = root
        self.enterContext(patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.output)}))
        self.page = AppTest.from_function(_reports_section, args=(str(root),), default_timeout=60)

    def add_stat(self, number, duration):
        attempt = f"{number:032x}"
        path = self.output / "Audits" / attempt / "audit.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "schema_version": 1,
            "attempt_id": attempt,
            "command": "stat",
            "status": "success",
            "started_utc": f"2026-01-02T10:{number:02}:00+00:00",
            "ended_utc": f"2026-01-02T10:{number:02}:15+00:00",
            "duration_seconds": duration,
            "work_units": 20,
            "arguments": {"resume": False, "export": "full", "dedupe": False},
            "selected_families": ["Naive"],
            "secret-sentinel": "private-draw-value",
        }
        path.write_text(json.dumps(record), encoding="utf-8")
        return attempt

    def chart(self):
        self.assertFalse(self.page.exception)
        plot, = self.page.get("plotly_chart")
        return json.loads(plot.proto.spec)

    def test_chart_reads_a_csv_fixture(self):
        self.output.mkdir()
        (self.output / "trends.csv").write_text(
            "attempt_id,command,status,started_utc,duration_seconds\n"
            f"{1:032x},stat,success,2026-01-02T10:01:00+00:00,2\n"
            f"{2:032x},optimize,stopped,2026-01-02T10:02:00+00:00,4\n"
            "private-path-sentinel,stat,failed,2026-01-02T10:03:00+00:00,6\n", encoding="utf-8"
        )
        self.page.run()
        chart = self.chart()
        self.assertEqual({trace["name"] for trace in chart["data"]}, {"Backtest", "Optimizer"})
        self.assertNotIn("sentinel", repr(chart))
        self.assertFalse(self.page.warning)

    def test_shows_slowdown_median_and_comparison_ids_and_recovers_csv(self):
        comparisons = [self.add_stat(number, 5) for number in range(1, 6)]
        target = self.add_stat(6, 11)
        self.page.run()
        self.chart()
        warning, = [element.value for element in self.page.warning]
        self.assertIn("5.00 s", warning)
        self.assertNotIn(target, warning)
        for comparison in comparisons:
            self.assertIn(comparison, warning)
        self.assertNotIn("sentinel", (self.output / "trends.csv").read_text(encoding="utf-8"))

    def test_reports_shows_chart_without_training_or_running_a_job(self):
        from streamlit.testing.v1 import AppTest

        self.add_stat(1, 5)
        source = Path(__file__).resolve().parents[2] / "src/dynamix/webapp/app.py"
        with (
            patch.object(runner, "_repo_root", return_value=self.root),
            patch.object(runner, "start_job", side_effect=AssertionError("Reports started a job")) as launch,
            patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(self.root / "synthetic-missing.csv")}),
        ):
            self.page = AppTest.from_file(str(source), default_timeout=60).run()
            self.assertFalse(self.page.get("plotly_chart"))
            self.page.sidebar.radio[0].set_value("Reports").run()
            launch.assert_not_called()
        self.assertTrue(any("No training yet" in warning.value for warning in self.page.warning))
        chart = self.chart()
        self.assertEqual([trace["name"] for trace in chart["data"]], ["Backtest"])

    def test_refresh_failure_keeps_previous_chart(self):
        self.add_stat(1, 5)
        run_trends.reconcile(self.root)
        before = (self.output / "trends.csv").read_bytes()
        self.add_stat(2, 5)
        with patch.object(run_trends, "write_atomic_text", side_effect=OSError("secret-sentinel")):
            self.page.run()
        self.chart()
        self.assertEqual([element.value for element in self.page.warning], ["The runtime trend could not be refreshed."])
        self.assertEqual((self.output / "trends.csv").read_bytes(), before)
        records, _ = audit_results.read_history(self.root)
        self.assertEqual(len(records), 2)
