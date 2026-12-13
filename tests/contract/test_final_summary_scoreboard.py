# -----------------------
# tests/contract/test_final_summary_scoreboard.py
# -----------------------
"""
E1.4 — honest EV/ROI + calibration scoreboard wired into the final summary.

Why: insight nobody reads is worthless. The verdict — did each strategy beat a random control,
and does it make or lose money — must be impossible to miss in the JSON artifact. These tests
pin that the summary carries a per-strategy scoreboard with every key numeric, and that the
edge identity (edge_eur = net_eur - baseline_net_eur) holds.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import numpy as np
import pandas as pd

from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
from tests._util import TempOutputRoot, chdir, seed_everything
from tests._cfg import TestOptConfig
from tests._typing import as_opt_config

from opt.opt_diagnostics import build_strategy_scoreboard

SCOREBOARD_KEYS = (
    "realized_ge_H_rate",
    "base_rate_ge_H",
    "qany_ece",
    "qany_brier",
    "net_eur",
    "baseline_net_eur",
    "edge_eur",
)


def _diag_rows() -> List[Dict[str, Any]]:
    return [
        {"optimizer": "greedy", "dataset_index": 101, "tickets_count": 2, "tickets": "x",
         "q_per_ticket": "[0.1]", "q_any": 0.20, "hit_threshold": 3,
         "realized_max_hits": 2, "success_ge_H": 0, "profit": -2.0, "arm": ""},
        {"optimizer": "greedy", "dataset_index": 102, "tickets_count": 2, "tickets": "x",
         "q_per_ticket": "[0.2]", "q_any": 0.30, "hit_threshold": 3,
         "realized_max_hits": 3, "success_ge_H": 1, "profit": 10.0, "arm": ""},
        {"optimizer": "milp", "dataset_index": 103, "tickets_count": 1, "tickets": "y",
         "q_per_ticket": "[0.05]", "q_any": 0.05, "hit_threshold": 3,
         "realized_max_hits": 0, "success_ge_H": 0, "profit": -1.0, "arm": ""},
    ]


def _baseline() -> Dict[str, Any]:
    # net_eur aggregate plus per-draw best hits so base_rate_ge_H can be computed for any H.
    return {"net_eur": -8.0, "best_hits_per_draw": [0, 1, 3, 2]}


def positive_edge_fixture(n):
    rows = [dict(_diag_rows()[0], dataset_index=i, profit=1 + i % 2, q_any=.05,
                 success_ge_H=0) for i in range(n)]
    return pd.DataFrame(rows), dict(net_eur=-n, draws=n, n_tickets=2,
                                    observations=[dict(dataset_index=i, profit=-1) for i in range(n)])


class TestVerdictWiring(unittest.TestCase):
    def test_draw_count_and_missing_probability(self):
        for n, missing, label in ((9, False, "UNCERTAIN"), (12, False, "ROBUST_EDGE"),
                                  (12, True, "UNCERTAIN")):
            with self.subTest(n=n, missing=missing):
                frame, control = positive_edge_fixture(n)
                if missing:
                    frame.loc[0, "q_any"] = float("nan")
                row = build_strategy_scoreboard(frame, eval_steps=list(range(n)),
                                                baseline=control)["greedy"]
                self.assertEqual((row["sample_status"], row["exposure"]), ("valid", "matched"))
                self.assertGreater(row["edge_eur_ci_low"], 0)
                self.assertGreater(row["edge_eur_ci_high"], row["edge_eur_ci_low"])
                self.assertEqual(row["verdict"], label)
                if missing:
                    self.assertEqual(row["verdict_reason"], "Calibration unavailable")

    def test_settings_change_persisted_verdict(self):
        from opt.opt_config import OptConfig
        from opt.opt_diagnostics import ensure_dirs, write_final_summary
        frame, control = positive_edge_fixture(12)
        with TempOutputRoot() as root, chdir(root):
            for width, ece, label in ((1.0, .1, "ROBUST_EDGE"), (.001, .1, "UNCERTAIN"),
                                      (1.0, .01, "WEAK_EDGE")):
                with self.subTest(width=width, ece=ece):
                    cfg = OptConfig(max_edge_width_per_draw=width, max_edge_ece=ece)
                    ensure_dirs(cfg)
                    write_final_summary(cfg, "test", "g", {}, {"eval_steps_dataset_index": list(range(12))},
                                        {}, frame, pd.DataFrame(), baseline=control)
                    summary = json.loads((cfg.opt_dir / "summary_current.json").read_text())
                    self.assertEqual(summary["scoreboard"]["greedy"]["verdict"], label)
                    settings = summary["uncertainty_settings"]
                    self.assertEqual((settings["max_edge_width_per_draw"], settings["max_edge_ece"]),
                                     (width, ece))

    def test_invalid_thresholds(self):
        from opt.opt_config import OptConfig
        for key, invalid in (("max_edge_width_per_draw", (0, -1, float("inf"), float("nan"))),
                             ("max_edge_ece", (-.01, 1.01, float("nan")))):
            for value in invalid:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    OptConfig(**{key: value})

    def test_invalid_strategy_console(self):
        from opt.opt_config import OptConfig
        from dynamix.entrypoints.orchestrator import _print_scoreboard_verdict
        frame, control = positive_edge_fixture(12)
        frame.loc[0, "profit"] = None
        board = build_strategy_scoreboard(frame, eval_steps=list(range(12)), baseline=control)
        with self.assertLogs("dynamix.opt", level="INFO") as logs:
            _print_scoreboard_verdict(board, OptConfig())
        self.assertTrue(any("greedy" in line and "measurements unavailable" in line
                            and "[UNCERTAIN]" in line for line in logs.output))


class TestScoreboardFunction(unittest.TestCase):
    def test_paired_subset_cannot_replace_the_planned_eval(self):
        first, second, _ = _diag_rows()
        control = dict(net_eur=-4, draws=2, n_tickets=2,
                       observations=[dict(dataset_index=i, profit=-2) for i in (101, 102)])
        row = build_strategy_scoreboard(pd.DataFrame([first, second]), eval_steps=[101, 102, 103],
                                        baseline=control)["greedy"]
        self.assertIsNone(row["edge_eur_ci_low"])
        self.assertIsNone(row["edge_eur_ci_high"])
        self.assertEqual(row["verdict"], "UNCERTAIN")

    def test_equal_counts_with_one_wrong_draw_id(self):
        first, second, _ = _diag_rows()
        frame = pd.DataFrame([first, second, dict(first, dataset_index=999)])
        board = build_strategy_scoreboard(frame, eval_steps=[101, 102, 103],
                                          baseline=dict(net_eur=-8, n_tickets=2, draws=3),
                                          distribution=dict(net_eur_by_seed=[-8]))
        row = board["greedy"]
        self.assertEqual(row["sample_status"], "valid")
        self.assertEqual(row["exposure"], "mismatched")
        self.assertIsNone(row["baseline_percentile"])
        self.assertEqual(row["verdict"], "UNCERTAIN")

    def test_control_rank_ties_endpoints_and_single_seed(self):
        first = dict(_diag_rows()[0], tickets_count=1)
        for controls, profit, expected in (([-10,-10,-5], -10, 100/3),
                                          ([-10,-10,-5], -11, 0), ([-10,-10,-5], 0, 100),
                                          ([-10], -10, 50)):
            row = build_strategy_scoreboard(
                pd.DataFrame([dict(first, profit=profit)]), eval_steps=[101],
                baseline=dict(net_eur=-8, draws=1, n_tickets=1, observations=[dict(dataset_index=101, profit=-8)]),
                distribution=dict(net_eur_by_seed=controls),
            )["greedy"]
            self.assertAlmostEqual(row["baseline_percentile"], expected)
            self.assertEqual(row["edge_eur_ci_low"], profit + 8)

    def test_strategies_keep_distinct_draws_and_exposure(self):
        first, second, _ = _diag_rows()
        third = dict(first, dataset_index=103)
        bandit = [dict(first, optimizer="bandit", hit_threshold=2, success_ge_H=1),
                  dict(third, optimizer="bandit", hit_threshold=4, tickets_count=0,
                       profit=0, success_ge_H=0)]
        df = pd.DataFrame([first, second, third, *bandit])
        control = dict(_baseline(), n_tickets=2, draws=3, best_hits_per_draw=[2, 3, 4])
        board = build_strategy_scoreboard(df, baseline=control, eval_steps=[101, 102, 103])
        self.assertEqual(board["greedy"]["exposure"], "matched")
        row = board["bandit"]
        self.assertEqual(row["exposure"], "mismatched")
        self.assertIsNone(row["baseline_percentile"])
        self.assertEqual((row["evaluated_draws"], row["planned_draws"]), (2, 3))
        self.assertEqual((row["actual_tickets"], row["control_tickets_per_draw"]), (2, 2))
        self.assertEqual(row["realized_ge_H_rate"], .5)
        self.assertEqual(row["base_rate_ge_H"], 1 / 3)
        self.assertEqual(row["net_eur"], -2)
        self.assertEqual((row["net_eur_ci_low"], row["net_eur_ci_high"]), (-4, 0))
        self.assertEqual((row["realized_rate_ci_low"], row["realized_rate_ci_high"]), (0, 1))

    def test_duplicate_draw_is_invalid_even_when_rows_equal(self):
        first = _diag_rows()[0]
        row = build_strategy_scoreboard(pd.DataFrame([first, first]))["greedy"]
        self.assertEqual(row["net_eur"], 2 * first["profit"])
        self.assertEqual(row["sample_status"], "invalid")
        self.assertIsNone(row["net_eur_ci_low"])

    def test_edge_eur_is_net_minus_baseline(self) -> None:
        df = pd.DataFrame(_diag_rows())
        board = build_strategy_scoreboard(df, baseline=_baseline(), n_bins=10)
        self.assertIn("greedy", board)
        g = board["greedy"]
        # greedy net = -2 + 10 = 8; baseline net = -8 -> edge = 16
        self.assertEqual(g["net_eur"], 8.0)
        self.assertEqual(g["baseline_net_eur"], -8.0)
        self.assertEqual(g["edge_eur"], g["net_eur"] - g["baseline_net_eur"])
        self.assertEqual(g["edge_eur"], 16.0)
        # greedy realized >=H over its 2 draws = 0.5
        self.assertEqual(g["realized_ge_H_rate"], 0.5)
        # baseline best hits [0,1,3,2] >= H=3 -> 1/4
        self.assertEqual(g["base_rate_ge_H"], 0.25)

    def test_all_keys_numeric(self) -> None:
        df = pd.DataFrame(_diag_rows())
        board = build_strategy_scoreboard(df, baseline=_baseline(), n_bins=10)
        for opt, row in board.items():
            for key in SCOREBOARD_KEYS:
                self.assertIn(key, row, f"{opt} missing {key}")
                self.assertIsInstance(row[key], float, f"{opt}.{key} must be numeric")


class TestSummaryArtifactScoreboard(unittest.TestCase):
    def setUp(self) -> None:
        seed_everything(12345)

    def _make_cfg(self, root: Path) -> TestOptConfig:
        opt_dir = root / "Output" / "Reports" / "Optimization"
        diag_dir = opt_dir / "Diagnostics"
        for d in [opt_dir, opt_dir / "State", diag_dir, diag_dir / "history", opt_dir / "Graphs"]:
            d.mkdir(parents=True, exist_ok=True)
        return TestOptConfig(
            exports_dir=str(root / "Output" / "Reports" / "Exports" / "StatGrid"),
            ts_list=["TS_1", "TS_2", "TS_3"],
            opt_dir=opt_dir,
            state_dir=opt_dir / "State",
            diag_dir=diag_dir,
            diag_history_dir=diag_dir / "history",
            graphs_dir=opt_dir / "Graphs",
            calibration_bins=8,
            code_version="qa-test",
            seed=12345,
        )

    def test_summary_contains_scoreboard_keys(self) -> None:
        with TempOutputRoot() as root:
            cfg0 = self._make_cfg(root)
            cfg = as_opt_config(cfg0)
            from opt.opt_diagnostics import ensure_dirs, write_final_summary

            ensure_dirs(cfg)
            diag_df = pd.DataFrame(_diag_rows())
            calib_df = pd.DataFrame()
            results = {"greedy": {"roi_total": 0.1}, "milp": {"roi_total": -0.5}}

            write_final_summary(
                cfg, "opt_x", "grid_x", {}, {}, results, diag_df, calib_df,
                baseline=_baseline(),
            )

            summary = json.loads((cfg0.opt_dir / "summary_current.json").read_text(encoding="utf-8"))
            self.assertIn("scoreboard", summary)
            board = summary["scoreboard"]
            self.assertIsNone(summary["uncertainty_settings"]["control_seed"])
            for opt in ("greedy", "milp"):
                self.assertIn(opt, board)
                for key in SCOREBOARD_KEYS:
                    self.assertIn(key, board[opt])
                    self.assertIsInstance(board[opt][key], (int, float))

    def test_absent_control_and_empty_diagnostics(self):
        from opt.opt_diagnostics import write_final_summary
        with TempOutputRoot() as root:
            cfg = as_opt_config(self._make_cfg(root))
            for rows in (_diag_rows(), []):
                write_final_summary(cfg, "test", "g", {}, {}, {}, pd.DataFrame(rows), pd.DataFrame())
                summary = json.loads((cfg.opt_dir / "summary_current.json").read_text())
                self.assertIsNone(summary["baseline_distribution"])
                if rows:
                    row = summary["scoreboard"]["greedy"]
                    self.assertEqual(row["edge_eur"], row["net_eur"])
                    self.assertIsNone(row["edge_eur_ci_low"])
                    self.assertIsNotNone(row["net_eur_ci_low"])
                else:
                    self.assertEqual(summary["scoreboard"], {})


class TestOptimizeArtifacts(unittest.TestCase):
    def test_seed_population_through_optimize(self):
        from dynamix.entrypoints import orchestrator
        from opt import opt_strategies
        from opt.opt_config import OptConfig

        frame = make_synthetic_statgrid(SyntheticGridSpec(n_steps=12))
        # A valid value unique to EVAL reveals even one leaked TS_1 truth in the pools.
        sentinel = frame.loc[(frame.dataset_index == 9) & (frame.ts == "TS_1"), "true"].iloc[0]
        train = frame.loc[frame.dataset_index <= 8]
        pools = {ts: g.true.tolist() for ts, g in train.groupby("ts")}
        self.assertNotIn(sentinel, pools["TS_1"])
        args = ["Orchestrator", "--run-id", "u1", "--train-end-step", "8",
                "--eval-start-step", "9", "--optimizer", "greedy", "--max-tickets", "1",
                "--baseline-seeds", "7", "--seed", "17", "--quiet"]
        cfg = OptConfig(max_tickets_per_draw=1)
        control = opt_strategies.random_ticket_baseline
        truths = opt_strategies.evaluation_truth(frame, cfg.ts_list, [9, 10, 11, 12])
        expected = [control(cfg, pools, seed=i, n_tickets=1, eval_truth=truths)["net_eur"]
                    for i in range(7)]
        analyses = []
        for _ in range(2):
            with TempOutputRoot() as root, chdir(root), patch.object(sys, "argv", args):
                write_statgrid_run_shards(frame, cfg.exports_dir / "u1")
                with patch.object(opt_strategies, "random_ticket_baseline", wraps=control) as calls:
                    orchestrator.main()
                self.assertEqual([c.kwargs["seed"] for c in calls.call_args_list], list(range(7)))
                for call in calls.call_args_list:
                    self.assertEqual(call.args[1], pools)
                    self.assertEqual(call.kwargs["eval_truth"], truths)
                current = json.loads((cfg.opt_dir / "summary_current.json").read_text())
                history, = cfg.opt_dir.glob("summary_*_u1_*.json")
                self.assertEqual(json.loads(history.read_text()), current)
                self.assertEqual(current["baseline"], control(cfg, pools, seed=17, n_tickets=1, eval_truth=truths))
                distribution = current["baseline_distribution"]
                settings = current["uncertainty_settings"]
                self.assertIn("paired", current["comparator_version"])
                self.assertEqual(current["config_identity"]["comparator_version"], current["comparator_version"])
                self.assertEqual(settings["control_seed"], 17)
                self.assertEqual(settings["bootstrap_seed"], 17)
                self.assertEqual(settings["distribution_first_seed"], 0)
                self.assertEqual(settings["distribution_seeds"], 7)
                self.assertEqual(distribution["n_seeds"], 7)
                self.assertEqual(distribution["net_eur_by_seed"], expected)
                self.assertEqual(set(current["scoreboard"]), {"greedy"})
                row = current["scoreboard"]["greedy"]
                rank = sum(1 if v < row["net_eur"] else 0.5 if v == row["net_eur"] else 0
                           for v in expected) * 100 / len(expected)
                self.assertEqual(row["baseline_percentile"], rank)
                for metric, point in (("net_eur", row["net_eur"]), ("edge_eur", row["edge_eur"]),
                                      ("realized_rate", row["realized_ge_H_rate"])):
                    self.assertLessEqual(row[f"{metric}_ci_low"], point)
                    self.assertLessEqual(point, row[f"{metric}_ci_high"])
                self.assertEqual(row["edge_eur"], row["net_eur"] - current["baseline"]["net_eur"])
                json.dumps(current, allow_nan=False)
                for key, value in zip(("p5", "p50", "p95"), np.percentile(expected, [5, 50, 95])):
                    self.assertEqual(distribution[key], value)
                analyses.append((distribution, current["scoreboard"]))
                self.assertNotIn("baseline_seeds", current["config_identity"])
                forecast_args = args + ["--action", "forecast", "--resume", "latest",
                                        "--baseline-seeds", "3"]
                # Resume and ticket generation are real. Supply synthetic next-step
                # candidates at the external model boundary, avoiding the owner's data.
                step = frame.loc[frame.dataset_index == 12].copy()
                step["dataset_index"] = 13
                with patch.object(sys, "argv", forecast_args), patch.object(
                    orchestrator, "_build_next_step_candidate_grid_via_stat",
                    return_value=(step, 13, 12),
                ):
                    orchestrator.main()
                forecast_path = cfg.state_dir / current["opt_run_id"] / "forecast.json"
                forecast = json.loads(forecast_path.read_text())
                self.assertEqual(forecast["config_identity"], current["config_identity"])
        self.assertEqual(*analyses)


if __name__ == "__main__":
    unittest.main()
