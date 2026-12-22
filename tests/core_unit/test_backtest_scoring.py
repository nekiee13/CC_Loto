from contextlib import nullcontext
import hashlib
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from dynamix import constants, stat
from dynamix.backtest import (
    _checkpoint_export_fields,
    _count_forecasting_models,
    _matching_roundings,
    _restore_resume_state,
    _select_resume_checkpoint,
)
from dynamix.candidate_grid import RoundingMode as Mode
from dynamix.naive_core import LEGACY_MODELS


class BacktestScoringTests(unittest.TestCase):
    def test_rounding_matches_keep_canonical_order_and_raw_values(self):
        self.assertEqual(_matching_roundings(6.5, 6), (
            Mode.TRUNCATE, Mode.FLOOR, Mode.HALF_TO_EVEN, Mode.HALF_DOWN,
        ))
        self.assertEqual(_matching_roundings(6.5, 7), (Mode.HALF_UP, Mode.CEIL, Mode.HALF_AWAY_FROM_ZERO))
        self.assertEqual(_matching_roundings(50.75, 50), (Mode.TRUNCATE, Mode.FLOOR))
        self.assertEqual(_matching_roundings(88.25, 50), ())
        self.assertEqual(_matching_roundings(12.0, 12), tuple(Mode))

    def test_checkpoint_export_metadata_records_only_an_active_directory(self):
        root = Path("reports") / "StatGrid"
        self.assertEqual(_checkpoint_export_fields("incremental", "fixture", root, True), {
            "export_mode": "incremental", "export_run_id": "fixture", "export_dir": str(root / "fixture"),
        })
        self.assertEqual(_checkpoint_export_fields("full", "fixture", root, False), {
            "export_mode": "full", "export_run_id": "fixture", "export_dir": "",
        })

    def test_forecast_count_uses_selected_model_maps_without_filtering_raw_values(self):
        forecasts = {"PCE": {"TS_1": 80.5}, "DynaMix": {}, "TFT": {"TS_1": 6.25, "TS_2": 18.25}}
        self.assertEqual(_count_forecasting_models(["PCE", "DynaMix", "TFT"], forecasts), 2)
        self.assertEqual(_count_forecasting_models(["DynaMix"], forecasts), 0)
        self.assertEqual(_count_forecasting_models(["TFT"], forecasts), 1)

    def test_overlay_witness_keeps_the_matched_integer_and_rounding_ids(self):
        forecasts = {"PCE": {"TS_1": 6.5}}
        cases = (
            (7, (Mode.HALF_UP, Mode.CEIL, Mode.HALF_AWAY_FROM_ZERO)),
            (6, (Mode.TRUNCATE, Mode.FLOOR, Mode.HALF_TO_EVEN, Mode.HALF_DOWN)),
        )
        with patch.multiple(stat, MODEL_NAMES=["PCE"], STATS_OVERLAY_STORE_ALL_HITS=True,
                            STATS_OVERLAY_MAX_CANDIDATES_PER_TS=0):
            for truth, modes in cases:
                with self.subTest(truth=truth):
                    hits, witnesses = stat.build_overlay_witness_for_step(pd.Series({"TS_1": truth}), forecasts)
                    self.assertEqual(hits, 1)
                    self.assertEqual(
                        [(item["rounded"], item["rounding"]) for item in witnesses["TS_1"]["all_hits"]],
                        [(truth, mode.value) for mode in modes],
                    )
                    self.assertEqual(witnesses["TS_1"]["best"]["pred"], 6.5)


class BacktestResumeTests(unittest.TestCase):
    def test_restore_legacy_defaults_and_report_a_window_change(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        warmup = stat.C.STATS_MIN_HISTORY
        draws = pd.DataFrame([[2, 3, 4, 5, 6, 2, 3]] * (warmup + 1), columns=constants.TS_COLUMNS)
        draws.attrs["input_csv_sha256"] = hashlib.sha256(draws.to_csv().encode()).hexdigest()
        segment = stat.training_segment(draws, [], warmup)
        segment["last_step"] = warmup
        stat.save_checkpoint(root, warmup, {"last_step": warmup, "training_segments": [segment]})
        checkpoint = stat.checkpoint_path(root, warmup)
        identity = {"models": list(LEGACY_MODELS), "warmup": warmup, "frequency_seed": None}
        state = {"training_window_rounds": 0}

        with patch.object(stat, "MIN_STAT_HISTORY", warmup), self.assertLogs(stat.log, "WARNING") as warnings:
            _restore_resume_state(checkpoint, draws, state, identity, effective_window=warmup)

        self.assertEqual(state["last_step"], warmup)
        self.assertEqual(state["overlay_witnesses"], [])
        self.assertEqual(state["recent_errors"], [])
        self.assertEqual(state["error_counts"], {"total": 0})
        self.assertEqual(state["training_window_rounds"], warmup)
        self.assertEqual(len(warnings.records), 2)
        self.assertIn("Assuming checkpoint window=0 (full history)", warnings.records[0].getMessage())
        self.assertIn(f"checkpoint=0, current_effective={warmup}", warnings.records[1].getMessage())

    def test_numbered_resume_selects_the_requested_step_over_latest(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        earlier_run, later_run = "a" * 32, "b" * 32
        stat.save_checkpoint(root, 4, {"last_step": 4}, run_id=earlier_run)
        stat.save_checkpoint(root, 8, {"last_step": 8}, run_id=later_run)
        earlier = stat.checkpoint_path(root, 4, run_id=earlier_run)
        later = stat.checkpoint_path(root, 8, run_id=later_run)
        os.utime(earlier, (1_800_000_000, 1_800_000_000))
        os.utime(later, (1_800_000_100, 1_800_000_100))

        self.assertEqual(_select_resume_checkpoint("latest", root), (later, later_run))
        self.assertEqual(_select_resume_checkpoint("4", root), (earlier, earlier_run))


class StatFacadeTests(unittest.TestCase):
    def test_patched_facade_drives_checkpoint_report_and_full_export(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        stats_dir, reports = root / "stats", root / "reports"
        executor = object()
        self.enterContext(patch.multiple(
            stat, MIN_STAT_HISTORY=1, MODEL_NAMES=["PCE"], TRAINING_WINDOW_ROUNDS=0,
            DEFAULT_STATS_DIR=stats_dir, OUTPUT_REPORTS_DIR=reports, EXPORT_ROOT_DIR=reports / "grid",
            STATS_EXPORT_GRID_DEFAULT=True, STATS_EXPORT_FLUSH_EVERY_STEPS=7,
        ))
        self.enterContext(patch.object(stat, "_setup_stat_logging", return_value=root / "log"))
        self.enterContext(patch.object(stat.DU, "ensure_output_dirs"))
        self.enterContext(patch.object(stat, "ProcessPoolExecutor", return_value=nullcontext(executor)))
        self.enterContext(patch.object(stat, "collect_model_forecasts_for_step", return_value=({"PCE": {}}, [])))
        save = self.enterContext(patch.object(stat, "save_checkpoint", wraps=stat.save_checkpoint))
        report = self.enterContext(patch.object(stat, "print_results"))
        exporter = Mock(export_dir=reports / "grid" / "test", completed_events=[])
        create_exporter = self.enterContext(patch.object(stat, "CandidateGridExporter", return_value=exporter))
        rebuild = self.enterContext(patch.object(stat, "rebuild_full_export_from_checkpoint_coverage"))
        draws = pd.DataFrame([[2, 3, 4, 5, 6, 2, 3]] * 3, columns=constants.TS_COLUMNS)
        draws.attrs["input_csv_sha256"] = hashlib.sha256(draws.to_csv().encode()).hexdigest()
        prefix = draws.iloc[:2].copy()
        prefix.attrs["input_csv_sha256"] = hashlib.sha256(prefix.to_csv().encode()).hexdigest()
        load = self.enterContext(patch.object(stat.DU, "load_lottery_data", return_value=(None, None, prefix)))

        stat.run_statistics(None, "none")
        self.assertEqual(save.call_args.args[:2], (stats_dir, 1))
        report.assert_called_once()
        create_exporter.assert_not_called()
        rebuild.assert_not_called()
        save.reset_mock()
        report.reset_mock()

        load.return_value = (None, None, draws)
        stat.run_statistics("latest", "full", dedupe=True)
        self.assertEqual(save.call_args.args[:2], (stats_dir, 2))
        report.assert_called_once()
        create_exporter.assert_called_once()
        rebuild.assert_called_once()
        run_id = rebuild.call_args.kwargs["export_run_id"]
        create_exporter.assert_called_once_with(reports / "grid", run_id, 7, dedupe=True)
        self.assertIs(rebuild.call_args.kwargs["executor"], executor)
        self.assertIs(rebuild.call_args.kwargs["exporter"], exporter)
        self.assertEqual(rebuild.call_args.kwargs["export_end_index_inclusive"], 1)
        exporter.step_completed.assert_called_once()

    def test_main_restores_overrides_between_calls(self):
        original = (stat.MIN_STAT_HISTORY, stat.STATS_MAX_WORKERS)
        observed = []

        def capture_settings(*args, **kwargs):
            observed.append((stat.MIN_STAT_HISTORY, stat.STATS_MAX_WORKERS))

        with TemporaryDirectory() as root, patch.dict(os.environ, {
            "DYNAMIX_OUTPUT_DIR": str(Path(root) / "Output"),
            "DYNAMIX_DATA_FILE": str(Path(root) / "synthetic-missing.csv"),
        }), patch.object(stat, "run_statistics", side_effect=capture_settings):
            first = (stat.C.STATS_MIN_HISTORY + 2, 1)
            second = (stat.C.STATS_MIN_HISTORY + 3, 3)
            for warmup, workers in (first, second):
                with patch.object(sys, "argv", ["dynamix-stat", "--warmup", str(warmup), "--workers", str(workers)]):
                    stat.main()
                self.assertEqual((stat.MIN_STAT_HISTORY, stat.STATS_MAX_WORKERS), original)
        self.assertEqual(observed, [first, second])
