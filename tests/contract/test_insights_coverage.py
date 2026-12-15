import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch

import pandas as pd

from dynamix import insights_report, viz
from dynamix.coverage_map import STATUSES, coverage_snapshot, training_segment
from dynamix.statgrid_schema import expand_deduped_grid


class CoverageMap(unittest.TestCase):
    def test_scoped_worker_errors_reach_grid_report_but_not_optimizer_frame(self):
        from dynamix import stat
        from dynamix.entrypoints import orchestrator
        from opt.opt_config import OptConfig
        from opt.opt_data import load_statgrid_run
        from tests._builders import SyntheticGridSpec, make_synthetic_statgrid
        from tests._util import chdir

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            cfg = OptConfig(grid_run_id="synthetic-failures", train_end_step=4, optimizer="greedy")
            model = "synthetic-ok"
            writer = stat.CandidateGridExporter(cfg.exports_dir, cfg.grid_run_id, 10)
            grid = make_synthetic_statgrid(SyntheticGridSpec(n_steps=8, models=(model,)))
            grid = grid.assign(run_id=cfg.grid_run_id, step_label="fixture", step_date="synthetic",
                               export_mode="full")
            writer.add_rows(grid.to_dict("records"))
            with patch.object(stat, "MODEL_NAMES", [model, "GRU", "PCE"]):
                for event in range(1, 9):
                    errors = [{"model": "Darts:GRU", "ts": "TS_1"},
                              {"model": "PCE", "ts": "TS_2"}] if event == 3 else []
                    writer.observe_event(event, errors)
                writer.flush()
                writer.publish_coverage([{"input_csv_sha256": "a" * 64}])
            plan = {}
            loaded = load_statgrid_run(cfg, cfg.grid_run_id, coverage_plan=plan)
            self.assertCountEqual(plan["failures"], [[3, "GRU", "TS_1"], [3, "PCE", "TS_2"]])
            coverage = coverage_snapshot(loaded, plan)
            for model, position in (("GRU", "TS_1"), ("PCE", "TS_2")):
                code = coverage["codes"][2][coverage["columns"].index((model, position))]
                self.assertEqual(STATUSES[int(code)], "Failed")
            with patch.object(orchestrator, "_fit_engine_from_grid", side_effect=StopIteration) as fit:
                with self.assertRaises(StopIteration):
                    orchestrator._run_optimize(cfg)
            self.assertNotIn("coverage_plan", fit.call_args.kwargs["grid"].attrs)

    def test_outage_and_half_tie_match_both_surfaces(self):
        events = [10, 20, 35, 40]
        rows = []
        for i, truth in zip(events, (5, 4, 6, 6)):
            for model in ("online", "outage"):
                if model == "outage" and i >= 35:
                    continue
                for rid, ball in enumerate((4, 5, 4, 5, 4, 4, 5), 1):
                    if i == 40 and rid == 7:
                        continue
                    rows.append((i, "TS_1", model, rid, 4.5, truth, ball))
        grid = pd.DataFrame(rows, columns=["dataset_index", "ts", "model", "rounding_id",
                                           "pred", "true", "rounded"])
        plan = dict(events=events, models=["online", "outage", "disabled"], positions=["TS_1"],
                    failures=[(35, "outage", "TS_1")], skipped_models=["disabled"])
        payload = coverage_snapshot(grid, plan)
        groups = grid.groupby(["dataset_index", "model", "ts", "pred", "true", "rounded"])
        compressed = groups.rounding_id.agg(lambda ids: ",".join(map(str, ids))).reset_index(
            name="rounding_ids")
        self.assertEqual(coverage_snapshot(expand_deduped_grid(compressed), plan), payload)
        run = insights_report.SavedRun("synthetic", "a" * 64, {"opt_run_id": "synthetic",
                                       "backtest_coverage": payload, "scoreboard": {}}, 0)
        section = insights_report.prepare_run(run)[0]
        expected = [["Skipped"] * 4, ["Hit", "Near miss", "Miss", "Incomplete"],
                    ["Hit", "Near miss", "Failed", "Absent"]]
        heat = section.figure.to_plotly_json()["data"][0]
        self.assertEqual(heat["text"], expected)
        self.assertEqual(heat["z"], [[STATUSES.index(s) for s in row] for row in expected])
        self.assertEqual(heat["colorbar"]["ticktext"], list(STATUSES))
        self.assertEqual(section.frame.iloc[:, 1:].T.values.tolist(), expected)
        html = insights_report.render_html(run, [section])
        for label in STATUSES:
            self.assertIn(f"<td>{label}</td>", html)
        # A conflicting forecast or truth cannot manufacture a hit.
        conflict = grid.iloc[[0]].assign(pred=4.75)
        amended = coverage_snapshot(pd.concat([grid, conflict]), plan)
        self.assertEqual(amended["codes"][0][1], str(STATUSES.index("Incomplete")))

    def test_ordered_history_and_privacy(self):
        frame = pd.DataFrame({"TS_1": [2, 4, 3]},
                             index=pd.date_range("2020-01-03", periods=3))
        frame.attrs["input_csv_sha256"] = "a" * 64
        first = training_segment(frame, [], 1)
        self.assertEqual(training_segment(frame, [first], 2)["relationship"], "same file")
        frame.attrs["input_csv_sha256"] = "b" * 64
        self.assertEqual(training_segment(frame, [first], 2)["relationship"], "same parsed history")
        self.assertEqual(training_segment(frame.iloc[::-1], [first], 2)["relationship"], "changed history")
        self.assertEqual(training_segment(frame, [{"relationship": "unknown"}], 2)["relationship"], "unknown")
        self.assertEqual(set(first), {"first_step", "last_step", "row_count", "input_csv_sha256",
                                      "parsed_sha256", "relationship"})

    def test_historical_and_malformed_evidence(self):
        section = viz.prepare({"summary": {"scoreboard": {}}})[0]
        self.assertIsInstance(section, viz.Unavailable)
        data = {"version": 1, "events": [2, 9], "columns": [["synthetic", "TS_1"]],
                "codes": ["0"], "planned": True}
        section = viz.prepare({"summary": {"backtest_coverage": data}})[0]
        self.assertIsInstance(section, viz.Unavailable)
