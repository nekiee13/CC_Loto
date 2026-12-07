"""Verify the display and ticket contracts at the actual artifact boundaries."""

import csv
import io
import json
import math
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

from dynamix import candidate_grid, constants, plotting
from dynamix.entrypoints import orchestrator
from dynamix.entrypoints.gui_table import forecast_row
from dynamix.entrypoints.run_cli import format_ball_val
from dynamix.webapp.results import load_forecast
from opt.opt_config import OptConfig
from opt.opt_engine import ConditionalProbEngine
from opt.opt_features import build_truth_history_tables
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid


class ForecastOutputMatrix(unittest.TestCase):
    def test_malformed_tickets_keep_valid_ticket_and_score_together(self):
        valid = [1, 2, 3, 4, 5, 6, 7]
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "forecast.json"
            for index in (0, 5):
                for bad in (0, 55, 3.5, None, float("inf"), float("nan"), "1e999999999"):
                    with self.subTest(index=index, bad=bad):
                        malformed = valid.copy()
                        malformed[index] = bad
                        path.write_text(json.dumps({"tickets": [malformed, valid],
                                                   "q_per_ticket": [0.8, 0.1], "q_any": 0.9}), encoding="utf-8")
                        view = load_forecast(path)
                        self.assertEqual(view.omitted_tickets, 1)
                        self.assertEqual(view.tickets, [valid])
                        self.assertEqual(view.ticket_rows()[0]["q"], 0.1)
                        self.assertIsNone(view.q_any)

    def test_plot_download_preserves_analytical_predictions(self):
        # The model's plot CSV contains continuous predictions for the chart.
        # Its TS fields differ in meaning from the displayed ticket download.
        columns = ["TS_1", "TS_6"]
        history = pd.DataFrame([[2, 3]], columns=columns)
        raw = [-2.0, 55.0, 3.5, float("nan"), float("inf")]
        forecasts = pd.DataFrame(dict.fromkeys(columns, raw), index=range(1, 6))
        forecasts["TS_2"] = 4.0  # keep the step when both tested series are missing
        with tempfile.TemporaryDirectory() as work, patch.object(constants, "OUTPUT_GRAPHS_DIR", Path(work)):
            _, csv_path = plotting.export_forecast_plot_and_csv(history, forecasts, "TS_1", "PCE")
            with csv_path.open(encoding="utf-8-sig", newline="") as stream:
                rows = [r for r in csv.DictReader(stream) if r["Segment"] == "Forecast"]
            self.assertEqual(len(rows), len(raw))
            for col in columns:
                self.assertEqual([float(r[col]) for r in rows[:3]], raw[:3])
                self.assertEqual(rows[3][col], "")
                self.assertEqual(float(rows[4][col]), float("inf"))

    def test_artifacts_for_main_and_bonus_predictions(self):
        grid = make_synthetic_statgrid(SyntheticGridSpec())
        train = list(range(1, 9))
        with tempfile.TemporaryDirectory() as work:
            cfg = OptConfig(state_dir=Path(work), max_tickets_per_draw=1)
            tables = build_truth_history_tables(
                grid[grid.dataset_index.isin(train)], ts_list=cfg.ts_list, steps_ordered=train
            )
            engine = ConditionalProbEngine(cfg, tables)
            engine.fit_on_train(grid, train)
            history = pd.DataFrame([[2, 3, 4, 5, 6, 2, 3]], columns=cfg.ts_list)
            for value, display, allowed in (
                (-2.0, (1, 1), ({1}, {1})),
                (55.0, (50, 12), ({50}, {12})),
                (3.5, (4, 4), ({3, 4}, {3, 4})),
                (float("nan"), (None, None), (set(), set())),
                (float("inf"), (None, None), (set(), set())),
            ):
                with self.subTest(value=value):
                    targets = ("TS_1", "TS_6")
                    raw = {ts: value if ts in targets else float(i + 1)
                           for i, ts in enumerate(cfg.ts_list)}
                    self.assertEqual(forecast_row("PCE", raw, targets),
                                     ["PCE", *["-" if n is None else n for n in display]])
                    self.assertEqual([format_ball_val(raw[ts], ts) for ts in targets],
                                     ["N/A" if n is None else str(n) for n in display])

                    def prediction(args):
                        ts = args[0]
                        return ts, {"PCE": raw[ts]}, []

                    with patch.object(orchestrator.DU, "load_lottery_data", return_value=(None, None, history)), \
                         patch.object(candidate_grid, "_forecast_single_series", side_effect=prediction):
                        step, index, _ = orchestrator._build_next_step_candidate_grid_via_stat(cfg=cfg)
                    self.assertTrue((step[["true", "hit", "abs_err"]] == 0).all().all())
                    for ts in targets:
                        evidence = step.loc[step.ts == ts]
                        if math.isfinite(value):
                            self.assertEqual(set(evidence.pred), {value})
                            self.assertEqual(set(evidence.rounding_id), set(range(1, 8)))
                            self.assertEqual(set(evidence.rounded), {math.floor(value), math.ceil(value)})
                        else:
                            self.assertTrue(evidence.empty)
                    with patch("opt.opt_strategies.HAS_PULP", False):
                        report = orchestrator._forecast_tickets(
                            cfg=cfg, engine=engine, step_df=step, forecast_dataset_index=index
                        )
                    self.assertEqual(len(report["tickets"]), 1)
                    ticket = report["tickets"][0]
                    self.assertEqual(len(ticket), 7)
                    events = {event["ts"]: event for event in engine.consume_fallback_events()}
                    for ts, candidates in zip(targets, allowed):
                        ball = ticket[cfg.ts_list.index(ts)]
                        if candidates:
                            self.assertIn(ball, candidates)
                            self.assertNotIn(ts, events)
                        else:
                            self.assertEqual(events[ts]["fallback_source"], "train_truth_frequency")
                            self.assertEqual(ball, events[ts]["fallback_value"])
                            self.assertGreater(tables.ts_value_counts[(ts, ball)], 0)
                    for ts, ball in zip(cfg.ts_list, ticket):
                        lo, hi = cfg.domain_for(ts)
                        self.assertTrue(lo <= ball <= hi)
                    path = orchestrator._write_forecast_report(cfg=cfg, opt_run_id="fixture", report=report)
                    self.assertEqual(json.loads(path.read_bytes()), report)
                    view = load_forecast(path)
                    self.assertEqual(view.tickets, [ticket])
                    self.assertEqual(view.q_per_ticket, report["q_per_ticket"])
                    # Intercept the UI sink only. Run the actual parser, table and CSV writer.
                    ui = Mock()
                    with patch.dict(sys.modules, {"streamlit": ui}):
                        page = runpy.run_module("dynamix.webapp.app")
                    with patch.object(page["project_state"], "read_project_status",
                                      return_value=SimpleNamespace(forecast_path=path)):
                        page["_render_latest_tickets"]()
                    table = ui.dataframe.call_args.args[0]
                    self.assertEqual(table[cfg.ts_list].iloc[0].tolist(), ticket)
                    records = list(csv.DictReader(io.StringIO(ui.download_button.call_args.args[1])))
                    self.assertEqual(len(records), 1)
                    self.assertEqual([int(records[0][ts]) for ts in cfg.ts_list], ticket)
