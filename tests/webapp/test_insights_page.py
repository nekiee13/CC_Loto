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
        missing_control = "Permutation evidence unavailable for this historical or resumed summary."
        self.assertIn(missing_control, [item.value for item in self.page.info])
        self.page.button[0].click().run()
        report, = (self.reports / "Insights").glob("*.html")
        html = report.read_text(encoding="utf-8")
        self.assertIn("Mixed draw data", html)
        self.assertIn(missing_control, html)

    def test_realistic_coverage_map_page_and_report(self):
        events = list(range(198, 598))
        models = ["GRU", "TCN", "LSTM", "Transformer", "PCE", "DynaMix", "naive-last", "analytic-mode"]
        columns = [[model, f"TS_{s}"] for model in models for s in range(1, 8)]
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
        self.assertEqual(html.count("<td>"), 400 * 57 + 2 * 400 * 8 * 8)
        self.assertIn("22,400 cells", html)
        self.assertEqual(len(self.page.get("plotly_chart")), 11)
        print(f"U19.5 synthetic size: 22400 cells and ten timeline panels, {report.stat().st_size} HTML bytes, "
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

    def test_timeline_window_position_and_grid_choice(self):
        from tests.contract.test_insights_timeline import fixture
        path = self.opt / "summary_synthetic_break.json"
        path.write_text(json.dumps(dict(opt_run_id="synthetic-break", scoreboard={},
                                        backtest_coverage=fixture())), encoding="utf-8")
        before = path.read_bytes()
        (self.reports / "Exports/StatGrid/damaged").mkdir(parents=True)
        with patch.object(insights_report, "read_grid", wraps=insights_report.read_grid) as load:
            self.open()
            self.page.text_input[0].set_value("3").run()
            self.page.selectbox[1].set_value("TS_1").run()
            data = self.page.dataframe[1].value
            trace = json.loads(self.page.get("plotly_chart")[1].proto.spec)["data"][0]
            self.assertEqual(trace["y"][3], 2/3)
            self.assertEqual(data.query("Event == '14' and Model == 'GRU'")["Hit rate"].item(), str(2/3))
            self.page.button[0].click().run()
            target, = (self.reports / "Insights").glob("*-w3-TS_1.html")
            self.assertIn("<td>0.6666666666666666</td>", target.read_text(encoding="utf-8"))
            for value in ("0", "-2", "1.5"):
                self.page.text_input[0].set_value(value).run()
                self.assertIn("positive whole number", self.page.warning[0].value)
            self.page.text_input[0].set_value("90").run()
            self.assertEqual(set(self.page.dataframe[1].value.Window), {"Partial"})
            load.assert_not_called()
            source = next(r for r in self.page.radio if r.label == "Evidence source")
            source.set_value("StatGrid").run()
            load.assert_not_called()
            self.page.selectbox[0].set_value("damaged").run()
            self.assertTrue(self.page.warning)
            self.assertFalse(self.page.exception)
            next(r for r in self.page.radio if r.label == "Evidence source").set_value("Saved summary").run()
            self.assertTrue(self.page.get("plotly_chart"))
        self.assertEqual(path.read_bytes(), before)

    def test_rounding_panel_at_scale_and_star_confirmation(self):
        import pandas as pd
        from dynamix.coverage_map import grid_evidence
        from tests.contract.test_insights_roundings import fixture
        template = fixture()
        models = ["GRU", "TCN", "LSTM", "Transformer", "PCE", "DynaMix", "naive-last", "analytic-mode"]
        events = pd.DataFrame({"event": range(400), "dataset_index": [2, 5, 8, 13] * 100})
        grid = template[template.ts == "TS_1"].merge(events, on="dataset_index").drop(
            columns=["model", "ts", "dataset_index"]).rename(columns={"event": "dataset_index"})
        grid = grid.merge(pd.DataFrame({"model": models}), how="cross").merge(
            pd.DataFrame({"ts": viz.POSITIONS}), how="cross")
        started = time.monotonic()
        evidence = grid_evidence(grid)
        build = time.monotonic() - started
        path = self.opt / "summary_synthetic_roundings.json"
        baseline = dict(opt_run_id="synthetic", scoreboard={}, backtest_coverage=evidence["backtest_coverage"])
        payload = json.dumps(dict(baseline, rounding_comparison=evidence["rounding_comparison"]))
        added = len(payload.encode()) - len(json.dumps(baseline).encode())
        path.write_text(payload, encoding="utf-8")
        started = time.monotonic()
        self.open()
        elapsed = time.monotonic() - started
        self.assertEqual(len(self.page.get("plotly_chart")), 19)
        started = time.monotonic()
        self.page.button[0].click().run()
        report_time = time.monotonic() - started
        target, = (self.reports / "Insights").glob("*.html")
        print(f"Rounding comparison: {len(grid)} rows, {added} added summary bytes, {build:.3f}s aggregation "
              f"including coverage, {elapsed:.3f}s page, {report_time:.3f}s report action including rerender, "
              f"{target.stat().st_size} HTML bytes", flush=True)
        self.page.selectbox[1].set_value("TS_6").run()
        self.page.selectbox[2].set_value("Before change").run()
        self.assertEqual(self.page.dataframe[-1].value["Expected hits"].iloc[0], "—")
        self.page.checkbox[-1].check().run()
        table = self.page.dataframe[-1].value
        spec = json.loads(self.page.get("plotly_chart")[-1].proto.spec)["data"]
        expected = list(map(float, table["Expected hits"]))
        self.assertAlmostEqual(expected[0], 20.)
        self.assertEqual(spec[1]["y"], expected)
        self.assertEqual(table["Different balls"].iloc[0], "0")
        self.page.button[0].click().run()
        report, = (self.reports / "Insights").glob("*verified-stars.html")
        self.assertIn(f"<td>{table['Expected hits'].iloc[0]}</td>", report.read_text(encoding="utf-8"))

    def test_draw_history_report_stays_on_selected_snapshot(self):
        import hashlib
        from tests.contract.test_insights_positions import HISTORY
        csv = self.root / "synthetic-draws.csv"
        csv.write_bytes(HISTORY)
        original_digest = hashlib.sha256(HISTORY).hexdigest()
        self.open()
        self.page.radio[0].set_value("Draw CSV").run()
        self.assertFalse(self.page.get("plotly_chart"))
        self.page.text_input[0].set_value(str(csv)).run()
        self.page.button[0].click().run()
        self.assertFalse(self.page.exception)
        self.assertEqual(len(self.page.get("plotly_chart")), 5)
        self.assertEqual(self.page.dataframe[0].value["Count"].iloc[0], "1")
        self.page.checkbox[0].check().run()
        self.assertEqual(len(self.page.get("plotly_chart")), 9)

        updated = HISTORY.replace(b"1,2,3,4,5,7,8", b"2,3,4,5,6,7,8")
        csv.write_bytes(updated)
        self.page.button[1].click().run()
        self.assertEqual(self.page.dataframe[0].value["Count"].iloc[0], "1")
        self.assertTrue(any(original_digest in item.value for item in self.page.text))
        target, = (self.reports / "Insights").glob(f"draws-{original_digest}-*.html")
        self.assertIn("<td>0.2</td>", target.read_text(encoding="utf-8"))

        self.page.button[0].click().run()
        self.assertFalse(self.page.exception)
        self.assertEqual(self.page.dataframe[0].value["Count"].iloc[0], "0")
        self.assertEqual(len(self.page.get("plotly_chart")), 5)
        self.assertEqual(csv.read_bytes(), updated)

    def test_equity_page_and_history_report_share_values(self):
        from tests.contract.test_insights_equity import EVENTS, fixture
        summary, _ = fixture()
        path = self.opt / "summary_synthetic_equity.json"
        path.write_text(json.dumps(summary), encoding="utf-8")
        self.open()
        self.assertFalse(self.page.exception)
        table = self.page.dataframe[0].value
        spec = json.loads(self.page.get("plotly_chart")[0].proto.spec)["data"]
        self.assertEqual(spec[2]["x"], EVENTS)
        self.assertEqual(spec[2]["y"], list(map(float, table["Cumulative net EUR"])))
        self.assertEqual(spec[0]["y"], list(map(float, table["Random p5 EUR"])))
        self.assertEqual(table["Cumulative ticket cost EUR"].tolist(), ["4.0", "8.0", "12.0", "16.0"])
        self.page.button[0].click().run()
        target, = (self.reports / "Insights").glob("*.html")
        html = target.read_text(encoding="utf-8")
        self.assertIn("<td>40</td>", html)
        self.assertIn("<td>16.0</td>", html)
        self.assertIn(viz.EQUITY_GUIDE, html)

    def test_luck_check_snapshot_stays_with_selected_summary(self):
        from opt.opt_permutation import summarize
        from tests.contract.test_insights_permutation import control, fixture, valid

        summary = fixture(self.opt)
        original_bytes = summary.read_bytes()
        stamp = 1_700_000_000_000_000_000
        control(self.opt, "control_first.json", stamp)
        self.open()
        first_spec = json.loads(self.page.get("plotly_chart")[0].proto.spec)
        self.assertEqual(first_spec["data"][0]["y"], [2, 2])
        self.assertEqual(first_spec["layout"]["shapes"][0]["x0"], 10)
        self.assertEqual(self.page.dataframe[0].value["Shuffles"].tolist(), ["2", "2"])
        self.assertTrue(any("Permutation p = 0.6" in item.value for item in self.page.text))

        newer = summarize(valid(10), [valid(-5), valid(0), valid(0), valid(0)])
        control(self.opt, "control_second.json", stamp + 100_000_000, row=newer)
        self.page.text_input[0].set_value("2").run()
        self.assertTrue(any("Permutation p = 0.6" in item.value for item in self.page.text))
        next(button for button in self.page.button if button.label == "Generate offline report").click().run()
        first, = (self.reports / "Insights").glob("*.html")
        html = first.read_text(encoding="utf-8")
        self.assertIn("control_first.json", html)
        self.assertIn("Permutation p = 0.6", html)
        next(button for button in self.page.button if button.label == "Reload Luck check").click().run()
        self.assertTrue(any("Permutation p = 0.2" in item.value for item in self.page.text))
        next(button for button in self.page.button if button.label == "Generate offline report").click().run()
        second, = set((self.reports / "Insights").glob("*.html")) - {first}
        self.assertIn("control_second.json", second.read_text(encoding="utf-8"))
        self.assertEqual(first.read_text(encoding="utf-8"), html)
        self.assertEqual(summary.read_bytes(), original_bytes)

    def test_selected_grid_snapshot_survives_replacement_until_explicit_reload(self):
        from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
        folder = self.reports / "Exports/StatGrid/synthetic-independent"
        data = make_synthetic_statgrid(SyntheticGridSpec(n_steps=8))
        write_statgrid_run_shards(data, folder, parts=1)
        with patch.object(insights_report, "read_grid", wraps=insights_report.read_grid) as load:
            self.open()
            next(r for r in self.page.radio if r.label == "Evidence source").set_value("StatGrid").run()
            load.assert_not_called()
            self.page.selectbox[0].set_value(folder.name).run()
            first = self.page.session_state["insights_grid_snapshot"].digest
            write_statgrid_run_shards(data.assign(pred=data.pred + .25), folder, parts=1)
            self.page.text_input[0].set_value("3").run()
            next(b for b in self.page.button if b.label == "Generate offline report").click().run()
            self.assertEqual(load.call_count, 1)
            path = self.reports / "Insights" / f"grid-{first}-w3-All-positions.html"
            self.assertIn(f"StatGrid {folder.name}", path.read_text(encoding="utf-8"))
            next(b for b in self.page.button if b.label == "Reload selected grid").click().run()
            self.assertFalse(self.page.exception)
            self.assertEqual(load.call_count, 2)
            self.assertNotEqual(self.page.session_state["insights_grid_snapshot"].digest, first)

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
