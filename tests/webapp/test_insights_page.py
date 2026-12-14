import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from dynamix import constants, insights_report, viz
from tests.contract.test_insights_report import saved, synthetic


class InsightsPage(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reports = self.root / "Reports"
        self.opt = self.reports / "Optimization"
        self.opt.mkdir(parents=True)
        self.enterContext(patch.object(constants, "OUTPUT_REPORTS_DIR", self.reports))
        app = Path(__file__).resolve().parents[2] / "src/dynamix/webapp/app.py"
        self.page = AppTest.from_file(str(app), default_timeout=60)

    def open(self):
        from dynamix.webapp import state
        empty = state.ProjectStatus(False, 0, None, None, None, None, None, False, False)
        with patch.object(state, "read_project_status", return_value=empty):
            self.page.run()
            self.assertFalse(self.page.exception)
            self.page.sidebar.radio[0].set_value("Insights").run()
        self.assertFalse(self.page.exception)
        self.assertEqual(self.page.header[0].value, "Insights")

    def test_normal_navigation_and_empty_states(self):
        self.open()
        self.assertIn("No saved", self.page.info[0].value)
        saved(self.opt, "summary_fixture.json", 11.0)
        with patch.object(viz, "BUILDERS", ()):
            self.page.run()
        self.assertEqual(self.page.info[0].value, insights_report.EMPTY)

    def test_changed_history_warning_on_insights_and_report(self):
        path = self.opt / "summary_mixed.json"
        path.write_text(json.dumps(dict(opt_run_id="synthetic-mixed", scoreboard={},
                                        training_segments=[{"relationship": "changed history"}])),
                        encoding="utf-8")
        self.open()
        self.assertTrue(any("Mixed draw data" in item.value for item in self.page.text))
        self.page.button[0].click().run()
        report, = (self.reports / "Insights").glob("*.html")
        self.assertIn("Mixed draw data", report.read_text(encoding="utf-8"))

    def test_realistic_coverage_map_page_and_report(self):
        events = list(range(198, 598))
        columns = [[f"synthetic-{m}", f"TS_{s}"] for m in range(8) for s in range(1, 8)]
        codes = ["".join(str((i + col) % 7) for col in range(56)) for i in range(400)]
        data = dict(version=1, planned=True, events=events, columns=columns, codes=codes)
        path = self.opt / "summary_synthetic_size.json"
        path.write_text(json.dumps(dict(opt_run_id="synthetic-size", scoreboard={},
                                        backtest_coverage=data)), encoding="utf-8")
        started = time.monotonic()
        self.open()
        elapsed = time.monotonic() - started
        table = self.page.dataframe[0].value
        self.assertEqual(table.shape, (400, 57))
        spec = json.loads(self.page.get("plotly_chart")[0].proto.spec)["data"][0]
        self.assertEqual(spec["text"], table.iloc[:, 1:].T.values.tolist())
        self.page.button[0].click().run()
        self.assertFalse(self.page.exception)
        report, = (self.reports / "Insights").glob("*.html")
        html = report.read_text(encoding="utf-8")
        self.assertEqual(html.count("<td>"), 400 * 57)
        self.assertIn("22,400 cells", html)
        print(f"U19.6 synthetic size: 22400 cells, {report.stat().st_size} HTML bytes, "
              f"{elapsed:.3f}s AppTest cold navigation", flush=True)

    def test_damaged_sections_leave_both_neighboring_charts_visible(self):
        def malformed(evidence):
            return evidence["summary"]["scoreboard"]["beam"]["net_eur"].get("events")

        def figures(evidence):
            bad, = synthetic(evidence)
            bad.figure.update_layout(meta=object())
            good, = synthetic(evidence)
            good.figure.update_layout(title="Last synthetic chart")
            return [bad, good]

        saved(self.opt, "summary_fixture.json", 11.0)
        builders = (("first", synthetic), ("malformed", malformed), ("remaining", figures))
        with patch.object(viz, "BUILDERS", builders):
            self.open()
        self.assertEqual(len(self.page.get("plotly_chart")), 2)
        self.assertEqual(len(self.page.dataframe), 2)
        self.assertEqual([note.value for note in self.page.info], [
            "Saved evidence is malformed for this section.", "Saved values could not be displayed."
        ])

    def test_selected_history_survives_new_current_and_exports_same_values(self):
        old = saved(self.opt, "summary_older.json", -4.25)
        current = saved(self.opt, "summary_current.json", 18.0)
        digest = insights_report.read_run(old).digest
        before = old.read_bytes()
        self.enterContext(patch.object(viz, "BUILDERS", (("fixture", synthetic),)))
        self.open()
        self.page.selectbox[0].set_value(digest).run()
        saved(self.opt, current.name, 99.0)
        self.page.run()
        self.assertFalse(self.page.exception)
        table = self.page.dataframe[0].value
        self.assertEqual(table["Net EUR"].tolist(), ["0.0", "—", "-4.25"])
        spec = json.loads(self.page.get("plotly_chart")[0].proto.spec)
        self.assertEqual(spec["data"][0]["y"], [0.0, None, -4.25])
        self.assertEqual(spec["data"][0]["x"], [3, 5, 9])
        self.assertFalse((self.reports / "Insights").exists())
        self.page.button[0].click().run()
        self.assertFalse(self.page.exception)
        target = self.reports / "Insights" / f"run-{digest}.html"
        self.assertIn("<td>-4.25</td>", target.read_text(encoding="utf-8"))
        self.assertEqual(old.read_bytes(), before)

    def test_latest_opens_first_and_selected_current_survives_overwrite(self):
        latest = saved(self.opt, "summary_z_history.json", 7.0, "2026-12-01T10:00:00")
        current = saved(self.opt, "summary_current.json", -2.0, "2026-01-01T10:00:00")
        # The older run's file was copied later. Only generated_at orders these correctly.
        os.utime(latest, (1_700_000_000, 1_700_000_000))
        os.utime(current, (1_800_000_000, 1_800_000_000))
        latest_id = insights_report.read_run(latest).digest
        selected_id = insights_report.read_run(current).digest
        self.enterContext(patch.object(viz, "BUILDERS", (("fixture", synthetic),)))
        self.open()
        self.assertEqual(self.page.selectbox[0].value, latest_id)
        self.page.selectbox[0].set_value(selected_id).run()
        saved(self.opt, current.name, 99.0, "2026-12-14T10:00:00")
        self.page.run()
        self.assertFalse(self.page.exception)
        self.assertEqual(self.page.selectbox[0].value, selected_id)
        self.assertEqual(self.page.dataframe[0].value["Net EUR"].iloc[-1], "-2.0")
        self.page.button[0].click().run()
        target = self.reports / "Insights" / f"run-{selected_id}.html"
        self.assertIn("<td>-2.0</td>", target.read_text(encoding="utf-8"))
