"""F-009: historical truth and non-finite prediction boundaries."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from dynamix import candidate_grid as CG
from dynamix import constants as C
from dynamix import data_utils as DU
from dynamix import stat as ST
from dynamix.entrypoints import orchestrator as ORCH
from dynamix.lottery_rules import TRUTH_BOUNDS
from opt.opt_data import load_statgrid_run
from opt.opt_engine import ConditionalProbEngine
from opt.opt_features import build_truth_history_tables, compute_candidate_features_for_step
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
from tests._cfg import TestOptConfig
from tests._typing import as_opt_config


class TestTruthDomain(unittest.TestCase):
    def test_source_truth_bounds_and_integrality_before_float32(self) -> None:
        valid = {ts: [bounds[0], bounds[1]] for ts, bounds in TRUTH_BOUNDS.items()}
        with patch.object(C, "INDEX_MODE", "event"):
            converted = DU._convert_to_numeric_and_align_frequency(pd.DataFrame(valid), None)
        self.assertEqual(len(converted), 2)

        for ts, (low, high) in TRUTH_BOUNDS.items():
            for bad_value in (low - 1, high + 1, low + 0.5, low + 1e-8):
                with self.subTest(ts=ts, bad_value=bad_value):
                    invalid = pd.DataFrame({name: [bounds[0]] for name, bounds in TRUTH_BOUNDS.items()})
                    invalid[ts] = invalid[ts].astype(float)
                    invalid.at[0, ts] = bad_value
                    with patch.object(C, "INDEX_MODE", "event"):
                        with self.assertRaises(ValueError) as caught:
                            DU._convert_to_numeric_and_align_frequency(invalid, None)
                    message = str(caught.exception)
                    self.assertIn(f"column '{ts}'", message)
                    self.assertIn("processed row position 0", message)
                    self.assertIn(f"expected integer {low}..{high}", message)

    def test_csv_loader_reports_bad_truth_without_using_another_row(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "invalid.csv"
            path.write_text(
                "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
                "01/01/2026,1,2,3,4,5,1,2\n"
                "02/01/2026,0,2,3,4,5,1,2\n",
                encoding="utf-8",
            )
            with patch.object(DU, "ensure_output_dirs"), patch.object(C, "INDEX_MODE", "event"):
                with self.assertRaises(ValueError) as caught:
                    DU.load_lottery_data(csv_path=path, min_history=0)
        message = str(caught.exception)
        self.assertIn("processed row position 1", message)
        self.assertIn("column 'TS_1'", message)
        self.assertIn("expected integer 1..46", message)

    def test_direct_grid_rejects_bad_truth_and_skips_nonfinite_prediction(self) -> None:
        true_row = pd.Series({ts: low for ts, (low, _) in TRUTH_BOUNDS.items()})
        forecasts = {"DynaMix": {"TS_1": float("nan")}, "PCE": {"TS_1": 1.0}}
        with patch.object(CG, "TS_LIST", ["TS_1"]), patch.object(CG, "MODEL_NAMES", ["DynaMix", "PCE"]):
            rows = CG.build_candidate_grid_rows(
                run_id="synthetic", export_mode="full", model_forecasts=forecasts,
                true_row=true_row, dataset_index=1, step_num=1, step_date="2026-01-01",
                effective_window=1,
            )
            self.assertEqual(len(rows), len(CG.RoundingMode))
            self.assertEqual({row["model"] for row in rows}, {"PCE"})
            true_row["TS_1"] = 0
            with self.assertRaisesRegex(ValueError, "expected integer 1..46"):
                CG.build_candidate_grid_rows(
                    run_id="synthetic", export_mode="full", model_forecasts=forecasts,
                    true_row=true_row, dataset_index=1, step_num=1, step_date="2026-01-01",
                    effective_window=1,
                )

    def test_next_step_forecast_keeps_unknown_truth_placeholders(self) -> None:
        forecasts = {"DynaMix": {"TS_1": 0.0}}
        with patch.object(CG, "TS_LIST", ["TS_1"]), patch.object(CG, "MODEL_NAMES", ["DynaMix"]):
            rows = CG.build_candidate_grid_rows(
                run_id="forecast", export_mode="forecast", model_forecasts=forecasts,
                true_row=pd.Series({"TS_1": 0}), dataset_index=1, step_num=1,
                step_date="N/A", effective_window=0,
            )
        self.assertEqual(len(rows), len(CG.RoundingMode))
        self.assertTrue(all(row["true"] == 0 and row["hit"] == 0 and row["abs_err"] == 0.0 for row in rows))

    def test_next_step_forecast_reports_nonfinite_skip(self) -> None:
        history = pd.DataFrame(
            {"TS_1": [1.0, 2.0]}, index=pd.to_datetime(["2026-01-01", "2026-01-02"])
        )
        error = {"ts": "TS_1", "model": "DynaMix", "kind": "non_finite_prediction",
                 "error": "Non-finite model prediction: nan"}
        forecast_result = ({"DynaMix": {}, "PCE": {"TS_1": 3.0}}, [error])
        with patch.object(ORCH.DU, "load_lottery_data", return_value=(None, history.index, history)), patch.object(
            ORCH, "collect_model_forecasts_for_step", return_value=forecast_result
        ):
            with self.assertLogs(ORCH.log, level="WARNING") as logged:
                step, _, _ = ORCH._build_next_step_candidate_grid_via_stat(
                    cfg=SimpleNamespace(ts_list=["TS_1"])
                )
        self.assertEqual(set(step["model"]), {"PCE"})
        self.assertTrue((step["true"] == 0).all() and (step["hit"] == 0).all())
        self.assertTrue(any("non_finite_predictions=1" in line for line in logged.output))

    def test_nonfinite_forecast_is_counted_while_other_model_continues(self) -> None:
        history = pd.DataFrame({"TS_1": [1.0]})
        result = ("TS_1", {"DynaMix": float("nan"), "PCE": 1.0}, [])
        with patch.object(CG, "TS_LIST", ["TS_1"]), patch.object(CG, "_forecast_single_series", return_value=result):
            forecasts, errors = CG.collect_model_forecasts_for_step(history, None)
        self.assertEqual(forecasts["DynaMix"], {})
        self.assertEqual(forecasts["PCE"], {"TS_1": 1.0})
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["kind"], "non_finite_prediction")
        state = {"error_counts": ST.init_error_counts(), "recent_errors": []}
        ST._log_worker_errors(errors, state=state, dataset_index=1, step_num=1)
        self.assertEqual(state["error_counts"]["total"], 1)
        self.assertEqual(state["error_counts"]["non_finite_predictions"], 1)
        self.assertEqual(state["error_counts"]["DynaMix"], 1)

    def test_direct_stats_never_credit_nonfinite_prediction(self) -> None:
        true_row = pd.Series({ts: low for ts, (low, _) in TRUTH_BOUNDS.items()})
        forecasts = {"DynaMix": {"TS_1": float("nan")}, "PCE": {"TS_1": 1.0}}
        with patch.object(ST, "TS_LIST", ["TS_1"]), patch.object(ST, "MODEL_NAMES", ["DynaMix", "PCE"]):
            hits, witness = ST.build_overlay_witness_for_step(true_row, forecasts)
            self.assertEqual(hits, 1)
            self.assertEqual(witness["TS_1"]["best"]["model"], "PCE")
            stats = ST.init_stats()
            multi = ST.init_multi_hit_counts()
            distribution = ST.init_hit_distribution()
            overlay = ST.init_overlay_distribution()
            ST.update_stats_for_step(
                stats, multi, distribution, overlay, true_row, forecasts,
                dataset_index=1, step_date="2026-01-01",
            )
            self.assertEqual(stats[CG.RoundingMode.TRUNCATE]["DynaMix"]["TS_1"], 0)
            self.assertEqual(stats[CG.RoundingMode.TRUNCATE]["PCE"]["TS_1"], 1)

    def test_full_export_reports_aggregate_skip_count(self) -> None:
        class Exporter:
            export_dir = Path("synthetic-only")

            def add_rows(self, rows):
                self.rows = rows

            def step_completed(self):
                pass

            def flush(self):
                pass

        error = {"ts": "TS_1", "model": "DynaMix", "kind": "non_finite_prediction",
                 "error": "Non-finite model prediction: nan", "history_len": 1}
        with patch.object(ST, "MIN_STAT_HISTORY", 1), patch.object(
            ST, "collect_model_forecasts_for_step", return_value=({}, [error])
        ), patch.object(ST, "build_candidate_grid_rows", return_value=[]):
            with self.assertLogs(ST.log, level="INFO") as logged:
                ST.rebuild_full_export_from_checkpoint_coverage(
                    ts_df=pd.DataFrame({"TS_1": [1, 2]}), executor=None,
                    exporter=Exporter(), export_run_id="synthetic", export_mode="full",
                    effective_window=1, export_end_index_inclusive=1,
                )
        self.assertTrue(any("non_finite_predictions=1" in line for line in logged.output))

    def test_candidate_features_and_optimizer_reject_nonfinite_inputs(self) -> None:
        grid = make_synthetic_statgrid(SyntheticGridSpec(
            n_steps=1, ts_list=("TS_1",), models=("DynaMix",), rounding_ids=(1,)
        ))
        tables = build_truth_history_tables(grid, ["TS_1"], [1])
        bad_pred = grid.copy()
        bad_pred.at[0, "pred"] = float("nan")
        with self.assertRaisesRegex(ValueError, "non-finite pred"):
            compute_candidate_features_for_step(
                bad_pred, ts_list=["TS_1"], tables=tables, abs_err_bins=10,
                rank_bins=10, freq_bins=10, gap_bins=10,
            )
        cfg = as_opt_config(TestOptConfig(exports_dir="synthetic-only", ts_list=["TS_1"]))
        engine = ConditionalProbEngine(cfg, tables)
        bad_hit = grid.copy()
        bad_hit.at[0, "hit"] = float("nan")
        with patch("opt.opt_engine.compute_candidate_features_for_step", return_value=bad_hit):
            with self.assertRaisesRegex(ValueError, "invalid hit"):
                engine.fit_on_train(grid, [1])
        bad_abs_err = grid.copy()
        bad_abs_err.at[0, "abs_err"] = float("nan")
        # A scoring step discards realized error before features are constructed.
        # Historical grid intake still validates the stored column separately.
        with patch.object(engine, "_predict_candidate_p", return_value=[0.5]):
            expected = engine.build_shortlists_for_step(grid, 1)
            self.assertEqual(engine.build_shortlists_for_step(bad_abs_err, 1), expected)
            self.assertEqual(expected["TS_1"][0].abs_err, 0.0)

    def test_historical_statgrid_rejects_bad_truth_or_float(self) -> None:
        spec = SyntheticGridSpec(n_steps=1, ts_list=("TS_1",), models=("DynaMix",), rounding_ids=(1,))
        for column, bad_value in (("true", 0), ("pred", float("nan")), ("abs_err", float("inf"))):
            with self.subTest(column=column), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                grid = make_synthetic_statgrid(spec)
                grid.at[0, column] = bad_value
                exports = root / "StatGrid"
                write_statgrid_run_shards(grid, exports / "bad_run", parts=1)
                cfg = as_opt_config(TestOptConfig(exports_dir=str(exports), ts_list=["TS_1"]))
                with self.assertRaises(ValueError) as caught:
                    load_statgrid_run(cfg, "bad_run")
                message = str(caught.exception)
                self.assertIn("grid_part_", message)
                self.assertIn("row=2", message)
                self.assertIn(f"column={column}", message)


if __name__ == "__main__":
    unittest.main()
