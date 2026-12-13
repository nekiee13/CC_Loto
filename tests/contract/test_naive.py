import csv
from datetime import datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from dynamix.demo import generate
from dynamix.naive_core import predict, selected_models


class NaiveFamily(unittest.TestCase):
    def test_fast_naive_runs_get_distinct_export_ids_at_the_same_clock_tick(self):
        from dynamix import stat
        from opt.opt_config import OptConfig
        from dynamix.entrypoints.orchestrator import _resolve_latest_grid_run_id
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(stat, "EXPORT_ROOT_DIR", root))
        with patch.object(stat, "datetime") as clock, patch.object(stat, "_EXPLICIT_RUN_ID", None):
            clock.now.return_value = datetime(2026, 12, 12, 9, 49, 31, 123456)
            with patch.object(stat, "MODEL_NAMES", ["naive-last"]):
                first = stat._make_export_run_id("incremental")
                marker = root / first / "existing-shard"
                marker.write_bytes(b"first export")
                second = stat._make_export_run_id("incremental")
                third = stat._make_export_run_id("full")
                self.assertLess(first, second)
                self.assertLess(second, third)
                self.assertEqual(marker.read_bytes(), b"first export")
                self.assertEqual(_resolve_latest_grid_run_id(OptConfig(exports_dir=root))[0], third)
            with patch.object(stat, "MODEL_NAMES", ["DynaMix"]):
                self.assertEqual(stat._make_export_run_id("full"), "statgrid_20261212_094931_full")

    def test_seeded_empirical_sampling_and_persistence(self):
        for i in range(1, 8):
            series = f"TS_{i}"
            values = [1, 1, 3, 5]
            np.testing.assert_array_equal(predict("naive-last", series, values, 24, 11), [5] * 24)
            sample = predict("naive-freq", series, values, 24, 11)
            self.assertEqual(set(sample), {1, 3, 5})
            np.testing.assert_array_equal(sample, predict("naive-freq", series, values, 24, 11))
            self.assertFalse(np.array_equal(sample, predict("naive-freq", series, values, 24, 12)))
            with self.assertRaises(ValueError):
                predict("naive-freq", series, [], 1, 11)
            with self.assertRaises(ValueError):
                predict("naive-last", series, [np.nan], 1, 11)

    def test_selection_order(self):
        heavy = ("DynaMix", "PCE", "GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")
        for mode, expected in (("legacy", heavy), ("naive", ("naive-last", "naive-freq")),
                               ("mixed", heavy + ("naive-last", "naive-freq"))):
            with patch.dict(os.environ, DYNAMIX_MODELS=mode):
                self.assertEqual(selected_models(), expected)

    def test_unknown_analytic_summary_is_refused(self):
        with patch.dict(os.environ, DYNAMIX_MODELS="analytic", DYNAMIX_ANALYTIC_SUMMARY="unknown"):
            with self.assertRaisesRegex(ValueError, "DYNAMIX_ANALYTIC_SUMMARY"):
                selected_models()

    def test_fair_generation_and_overwrite_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / f"{i}.csv" for i in range(3)]
            for path, seed in zip(paths, [41, 41, 42]):
                generate(path, 200, seed)
            first = paths[0].read_bytes()
            self.assertEqual(first, paths[1].read_bytes())
            self.assertNotEqual(first, paths[2].read_bytes())
            with self.assertRaises(FileExistsError):
                generate(paths[0], 200, 42)
            self.assertEqual(paths[0].read_bytes(), first)
            with paths[0].open() as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(rows[0], ["Date"] + [f"TS_{i}" for i in range(1, 8)])
            self.assertEqual(len(rows), 201)
            dates = [datetime.strptime(row[0], "%d/%m/%Y") for row in rows[1:]]
            self.assertEqual(dates, sorted(set(dates)))
            for row in rows[1:]:
                main, stars = list(map(int, row[1:6])), list(map(int, row[6:]))
                self.assertEqual(main, sorted(set(main)))
                self.assertEqual(stars, sorted(set(stars)))
                self.assertTrue(len(main) == 5 and 1 <= main[0] <= main[-1] <= 50)
                self.assertTrue(len(stars) == 2 and 1 <= stars[0] <= stars[-1] <= 12)

    def test_generator_protects_repository_input(self):
        from dynamix import constants
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(constants, "REPO_ROOT", root):
            data = root / "DATA.csv"
            with self.assertRaisesRegex(ValueError, "repository DATA.csv"):
                generate(data, 12, 42)
            self.assertFalse(data.exists())
            data.write_bytes(b"synthetic stand-in")
            with self.assertRaisesRegex(ValueError, "repository DATA.csv"):
                generate(data, 12, 42)
            self.assertEqual(data.read_bytes(), b"synthetic stand-in")

    def test_naive_listing_preserves_heavy_execution_evidence(self):
        from dynamix import health
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        data = root / "history.csv"
        generate(data, 200, 42)
        self.enterContext(patch.dict(os.environ, DYNAMIX_MODELS="naive", DYNAMIX_DATA_FILE=str(data),
                                     DYNAMIX_OUTPUT_DIR=str(root / "Output")))
        def installed(name):
            return {"status": "installed" if name in health.CORE else "missing"}
        self.enterContext(patch.object(health, "_dependency", side_effect=installed))
        for deep in (False, True):
            report = health.build_health_report(deep=deep)
            self.assertEqual(report["built_in_models"], ["naive-last", "naive-freq", "analytic-mode", "analytic-mean"])
            self.assertEqual(report["forecast_capability"], "unavailable")
            if deep:
                probed = {m for family in report["probes"].values() for m in family["models"]}
                self.assertEqual(probed, {"DynaMix", "PCE", "GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT"})

    def test_operator_docs_identify_built_in_models_and_health_scope(self):
        repo = Path(__file__).resolve().parents[2]
        for name in ("README.md", "docs/User_manual.md"):
            with self.subTest(name=name):
                prose = " ".join((repo / name).read_text(encoding="utf-8").split())
                for term in ("naive-last", "naive-freq", "built_in_models", "optional model families"):
                    self.assertIn(term, prose)


class NaiveControl(unittest.TestCase):
    def setUp(self):
        import pandas as pd
        from opt.opt_config import OptConfig
        self.cfg = OptConfig(optimizer="greedy", max_tickets_per_draw=1, beam=8, baseline_seeds=3)
        prior = (1, 2, 3, 4, 5, 1, 2)
        next_draw = (1, 2, 3, 8, 9, 3, 4)
        later = (5, 6, 7, 10, 11, 5, 6)
        rows = []
        for i, (pred, truth) in enumerate(((prior, prior), (prior, later),
                                           (prior, next_draw), (next_draw, later))):
            for ts, val, actual in zip(self.cfg.ts_list, pred, truth):
                for model, candidate in (("naive-last", val), ("naive-freq", val), ("PCE", actual)):
                    for rid in range(1, 8):
                        rows.append(dict(dataset_index=i, ts=ts, model=model, rounding_id=rid,
                                         pred=float(candidate), rounded=candidate, true=actual,
                                         abs_err=abs(candidate-actual), hit=int(candidate == actual)))
        self.grid = pd.DataFrame(rows)

    def evaluate(self, grid=None, cfg=None):
        from dynamix.entrypoints.orchestrator import _evaluate_naive_control
        return _evaluate_naive_control(cfg or self.cfg, "fixture", self.grid if grid is None else grid,
                                       [0, 1], [2, 3])

    def test_control_fit_and_two_draw_economics(self):
        from dataclasses import replace
        from dynamix.entrypoints import orchestrator as orch
        with patch.object(orch, "_fit_engine_from_grid", wraps=orch._fit_engine_from_grid) as fit:
            row = self.evaluate()
        fit_frame = fit.call_args.kwargs["grid"]
        self.assertEqual(set(fit_frame.model), {"naive-last", "naive-freq"})
        self.assertEqual(set(fit_frame.dataset_index), {0, 1})
        self.assertEqual([d["tickets"] for d in row["draws"]],
                         [[[1, 2, 3, 4, 5, 1, 2]], [[1, 2, 3, 8, 9, 3, 4]]])
        self.assertEqual([d["hits"] for d in row["draws"]], [[3], [0]])
        self.assertEqual([d["net_eur"] for d in row["draws"]], [8, -2])
        self.assertEqual((row["gross_eur"], row["cost_eur"], row["net_eur"]), (10, 4, 6))
        self.assertEqual(row["exposure"], "matched")
        self.assertEqual(row["candidate_filter"], ["naive-last", "naive-freq"])
        self.assertEqual(row["train_models"], ["naive-freq", "naive-last"])
        self.assertEqual(row["eval_models"], row["train_models"])
        settings = row["settings"]
        self.assertEqual((settings["max_tickets"], settings["beam"], settings["shortlist_m"],
                          settings["seed"], settings["baseline_seeds"]), (1, 8, 10, 123, 3))
        short = self.evaluate(cfg=replace(self.cfg, max_tickets_per_draw=2))
        self.assertEqual((short["exposure"], short["cost_eur"]), ("underfilled", 4))
        for key in ("q_any", "qany_ece", "net_eur_ci_low", "edge_eur", "verdict", "recommended"):
            self.assertNotIn(key, row)

    def test_incomplete_coverage_and_no_naive(self):
        self.assertIsNone(self.evaluate(self.grid[self.grid.model == "PCE"]))
        for index in (0, 2):
            subset = self.grid[~((self.grid.ts == "TS_7") & (self.grid.dataset_index == index)
                                 & (self.grid.model != "PCE"))]
            control = self.evaluate(subset)
            self.assertEqual(control["status"], "unavailable")
            self.assertEqual(control["missing"], [{"dataset_index": index, "ts": "TS_7"}])
            self.assertNotIn("net_eur", control)
        freq = self.evaluate(self.grid[self.grid.model == "naive-freq"])
        self.assertEqual((freq["models_present"], freq["net_eur"]), (["naive-freq"], 6))
        scarce = self.grid.copy()
        scarce.loc[scarce.dataset_index < 2, "hit"] = 0
        self.assertIn("TRAIN", self.evaluate(scarce)["reason"])

    def test_walkforward_keeps_control_out_of_recommendations(self):
        import json
        from dataclasses import replace
        from dynamix.entrypoints.orchestrator import _run_optimize
        from tests._builders import write_statgrid_run_shards
        from tests._util import chdir
        with tempfile.TemporaryDirectory() as root, chdir(Path(root)):
            cfg = replace(self.cfg, grid_run_id="fixture", validation="walk-forward", fold_train_size=2,
                          fold_eval_size=2, quiet=True)
            write_statgrid_run_shards(self.grid, cfg.exports_dir / "fixture")
            _run_optimize(cfg)
            fold_path, = cfg.opt_dir.rglob("summary_current.json")
            fold = json.loads(fold_path.read_text())
            self.assertEqual(fold["scoreboard"]["naive_greedy"]["net_eur"], 6)
            self.assertEqual(set(fold["results"]), {"greedy"})
            from dynamix.webapp.optimize_results import load_summary
            view = load_summary(fold_path)
            displayed, = [r for r in view.scoreboard_rows() if r.get("role") == "descriptive_control"]
            self.assertEqual((displayed["verdict"], displayed["net_eur"], displayed["cost_eur"]),
                             ("Descriptive", 6, 4))
            self.assertIsNone(displayed["edge_eur"])
            self.assertIsNone(displayed["q_any ECE"])
            path, = cfg.opt_dir.glob("walkforward_summary_*.json")
            report = json.loads(path.read_text())
            for key in ("rows", "aggregates"):
                self.assertEqual({row["strategy"] for row in report[key]}, {"greedy"})
            self.assertNotIn("naive_greedy", json.dumps(report["strategy_evaluation"]))

    def test_reported_comparison_requires_matching_exposure(self):
        import json
        from dataclasses import replace
        from dynamix.entrypoints.orchestrator import _run_optimize
        from tests._builders import write_statgrid_run_shards
        from tests._util import chdir
        with tempfile.TemporaryDirectory() as root, chdir(Path(root)):
            for name, grid, k in (("legacy", self.grid[self.grid.model == "PCE"], 1),
                                  ("mixed", self.grid, 1), ("underfilled", self.grid, 2)):
                # Retain two TRAIN classes for the ordinary selector in the historical fixture.
                grid = grid.copy()
                if name == "legacy":
                    grid.loc[grid.dataset_index == 1, ["pred", "rounded"]] += 1
                    grid.loc[grid.dataset_index == 1, ["abs_err", "hit"]] = [1, 0]
                cfg = replace(self.cfg, grid_run_id=name, train_end_step=2, eval_start_step=3,
                              max_tickets_per_draw=k, quiet=True)
                write_statgrid_run_shards(grid, cfg.exports_dir / name)
                _run_optimize(cfg)
                summary = json.loads((cfg.opt_dir / "summary_current.json").read_text())
                board = summary["scoreboard"]
                if name == "legacy":
                    self.assertEqual(set(board), {"greedy"})
                    self.assertNotIn("naive_comparison", board["greedy"])
                    legacy_keys = set(board["greedy"])
                else:
                    self.assertTrue(legacy_keys <= set(board["greedy"]))
                    self.assertEqual(board["greedy"]["edge_eur"],
                                     board["greedy"]["net_eur"] - summary["baseline"]["net_eur"])
                    if k == 2:
                        self.assertIn("unavailable", board["greedy"]["naive_comparison"])
                        self.assertNotIn("observed_net_minus_naive_eur", board["greedy"])
                    else:
                        diff = board["greedy"]["net_eur"] - 6
                        self.assertEqual(board["greedy"]["observed_net_minus_naive_eur"], diff)
                        self.assertEqual(board["greedy"]["naive_comparison"],
                                         "tied" if diff == 0 else ("higher" if diff > 0 else "lower"))

    def test_matched_control_requires_each_strategy_to_match_and_have_valid_observations(self):
        import json
        import pandas as pd
        from opt.opt_diagnostics import ensure_dirs, write_final_summary
        from tests._util import chdir

        control = self.evaluate()
        self.assertEqual((control["status"], control["exposure"]), ("measured", "matched"))
        diagnostics = []
        for strategy in ("greedy", "milp", "bandit"):
            for draw in control["draws"]:
                underfilled = strategy == "milp" and draw["dataset_index"] == 2
                invalid = strategy == "bandit" and draw["dataset_index"] == 3
                diagnostics.append(dict(optimizer=strategy, dataset_index=draw["dataset_index"],
                                        tickets_count=0 if underfilled else 1, hit_threshold=3,
                                        profit=0 if underfilled else draw["net_eur"], q_any=0.5,
                                        success_ge_H=2 if invalid else int(draw["best_hits"] >= 3)))
        with tempfile.TemporaryDirectory() as root, chdir(Path(root)):
            ensure_dirs(self.cfg)
            write_final_summary(self.cfg, "run", "fixture", {}, {"eval_steps_dataset_index": [2, 3]},
                                {}, pd.DataFrame(diagnostics), pd.DataFrame(),
                                baseline=dict(draws=2, n_tickets=1, net_eur=-4), naive_control=control)
            board = json.loads((self.cfg.opt_dir / "summary_current.json").read_text())["scoreboard"]
        self.assertEqual(board["greedy"]["naive_comparison"], "tied")
        self.assertEqual(board["greedy"]["observed_net_minus_naive_eur"], 0)
        for strategy, exposure, status in (("milp", "mismatched", "valid"), ("bandit", "matched", "invalid")):
            with self.subTest(strategy=strategy):
                row = board[strategy]
                self.assertEqual((row["exposure"], row["sample_status"]), (exposure, status))
                self.assertTrue(row["naive_comparison"].startswith("unavailable"))
                self.assertNotIn("observed_net_minus_naive_eur", row)
