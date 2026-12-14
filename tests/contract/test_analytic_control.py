import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from opt.opt_analytic import analytic_reference, rule_tickets
from opt.opt_config import OptConfig
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
from tests._util import chdir


class AnalyticControl(unittest.TestCase):
    def test_exact_ranking_against_exhaustive_small_pool(self):
        scores = [{i+1: 4, i+2: 3, i+3: 3} for i in range(5)]
        scores += [{1: 3, 2: 2, 3: 1}, {2: 1, 3: 2, 4: 3}]
        legal = [t for t in itertools.product(*scores) if all(t[i] < t[i+1] for i in (0, 1, 2, 3, 5))]
        ordered = sorted(legal, key=lambda t: (-sum(row[x] for row, x in zip(scores, t)), t))
        with patch("opt.opt_analytic._position_scores", return_value=scores):
            rule_tickets.cache_clear()
            self.addCleanup(rule_tickets.cache_clear)
            for overlap in (0, 3, 7):
                chosen = []
                for ticket in ordered:
                    if all(sum(x == y for x, y in zip(other, ticket)) <= overlap for other in chosen):
                        chosen.append(ticket)
                    if len(chosen) == 5:
                        break
                self.assertEqual(rule_tickets(5, overlap), tuple(chosen))

    def test_reference_search_limits_and_reuse(self):
        from opt.opt_analytic import _position_scores
        grid = pd.DataFrame({"model": ["analytic-mode"]})
        truth = {9: (1, 13, 25, 38, 50, 1, 12)}
        rule_tickets.cache_clear()
        self.addCleanup(rule_tickets.cache_clear)
        with patch("opt.opt_analytic._position_scores", wraps=_position_scores) as search:
            for budget, overlap in ((11, 3), (6, 0)):
                row = analytic_reference(OptConfig(max_tickets_per_draw=budget, max_overlap_k=overlap), grid, truth)
                self.assertIn("Analytic search limit", row["reason"])
                self.assertEqual(row["status"], "unavailable")
            search.assert_not_called()
            for budget, overlap in ((10, 3), (5, 0)):
                cfg = OptConfig(max_tickets_per_draw=budget, max_overlap_k=overlap)
                for _ in range(2):
                    self.assertEqual(analytic_reference(cfg, grid, truth)["actual_tickets"], budget)
            self.assertEqual(search.call_count, 2)

    def test_budget_paytable_and_independence_from_grid_predictions(self):
        grid = pd.DataFrame({"model": ["analytic-mode"], "pred": [0]})
        win = (1, 13, 25, 38, 50, 1, 12)
        loss = (2, 14, 26, 39, 49, 2, 11)
        for k in range(1, 6):
            cfg = OptConfig(max_tickets_per_draw=k)
            row = analytic_reference(cfg, grid, {9: win, 17: loss})
            self.assertEqual(row["role"], "descriptive_control")
            self.assertEqual(row["tickets"][0], win)
            self.assertEqual(len(set(row["tickets"])), k)
            self.assertEqual((row["eval_draw_ids"], row["actual_tickets"], row["cost_eur"]), ([9, 17], 2*k, 4*k))
            if k == 1:
                self.assertEqual(row["net_eur"], 999996)
            self.assertEqual(row["tickets"], analytic_reference(cfg, grid.assign(pred=99), {11: loss})["tickets"])
        self.assertIsNone(analytic_reference(cfg, grid.assign(model="legacy"), {9: win}))
        with patch("opt.opt_analytic.rule_tickets", return_value=[win]):
            self.assertEqual(analytic_reference(cfg, grid, {9: win})["status"], "unavailable")

    def test_optimizer_persists_descriptive_row(self):
        from dynamix.entrypoints.orchestrator import _run_optimize
        from dynamix.webapp.optimize_results import SummaryView

        with tempfile.TemporaryDirectory() as root, chdir(Path(root)):
            grid = make_synthetic_statgrid(SyntheticGridSpec(n_steps=12))
            copy = grid.loc[grid.model == grid.model.iloc[0]].copy()
            copy["model"] = "analytic-mode"
            cfg = OptConfig(grid_run_id="synthetic", optimizer="greedy", train_end_step=8,
                            eval_start_step=9, max_tickets_per_draw=1, baseline_seeds=3, quiet=True)
            write_statgrid_run_shards(pd.concat([grid, copy]), cfg.exports_dir / "synthetic")
            _run_optimize(cfg)
            summary = json.loads((cfg.opt_dir / "summary_current.json").read_text())
            board = summary["scoreboard"]
            ref, greedy = board["analytic_reference"], board["greedy"]
            self.assertEqual(ref["eval_draw_ids"], [9, 10, 11, 12])
            self.assertEqual(ref["actual_tickets"], greedy["actual_tickets"])
            self.assertEqual(greedy["observed_net_minus_analytic_eur"], greedy["net_eur"] - ref["net_eur"])
            self.assertNotIn("verdict", ref)
            display = {row["Optimizer"]: row for row in SummaryView(ok=True, scoreboard=board).scoreboard_rows()}
            self.assertEqual(display["Analytic reference"]["verdict"], "Descriptive")
            self.assertEqual(display["greedy"]["net minus analytic (EUR)"], greedy["observed_net_minus_analytic_eur"])
            from dataclasses import replace
            _run_optimize(replace(cfg, max_tickets_per_draw=11))
            oversized = json.loads((cfg.opt_dir / "summary_current.json").read_text())
            self.assertIn("greedy", oversized["results"])
            self.assertEqual(oversized["scoreboard"]["analytic_reference"]["status"], "unavailable")

    def test_forecast_budget_must_match_saved_optimizer(self):
        from opt.opt_state import validate_resume_or_fail

        identity = OptConfig(max_tickets_per_draw=1).config_identity()
        state = dict(grid_run_id="synthetic", config_identity=identity, grid_fingerprint={})
        args = dict(grid_run_id="synthetic", grid_fingerprint={}, slice_info={}, action="forecast")
        validate_resume_or_fail(state, config_identity=identity, **args)
        with self.assertRaisesRegex(RuntimeError, "config identity mismatch"):
            validate_resume_or_fail(state, config_identity=OptConfig(max_tickets_per_draw=5).config_identity(), **args)

    def test_comparison_requires_matching_draws_stakes_and_exposure(self):
        from opt.opt_diagnostics import ensure_dirs, write_final_summary

        with tempfile.TemporaryDirectory() as root, chdir(Path(root)):
            cfg = OptConfig(max_tickets_per_draw=1)
            ensure_dirs(cfg)
            grid = pd.DataFrame({"model": ["analytic-mode"]})
            reference = analytic_reference(cfg, grid, {9: (2, 14, 26, 39, 49, 2, 11)})
            baseline = dict(draws=1, n_tickets=1, net_eur=-2)
            diag = dict(optimizer="greedy", dataset_index=9, tickets_count=1, hit_threshold=3,
                        q_any=.2, success_ge_H=0, profit=-2)
            for change, count in (({}, 1), ({}, 0), ({"eval_draw_ids": [10]}, 1),
                                  ({"cost_eur": 4}, 1), ({"payout_by_hits": {7: 1}}, 1)):
                with self.subTest(change=change, count=count):
                    board = write_final_summary(cfg, "test", "synthetic", {}, {"eval_steps_dataset_index": [9]},
                                                {}, pd.DataFrame([dict(diag, tickets_count=count)]), pd.DataFrame(),
                                                baseline=baseline, analytic_control=dict(reference, **change))
                    row = board["greedy"]
                    if change or not count:
                        self.assertTrue(row["analytic_comparison"].startswith("unavailable"))
                        self.assertNotIn("observed_net_minus_analytic_eur", row)
                    else:
                        self.assertEqual(row["analytic_comparison"], "tied")
                        self.assertEqual(row["observed_net_minus_analytic_eur"], 0)
            for profit, label, difference in ((8, "higher", 10), (-5, "lower", -3)):
                board = write_final_summary(cfg, "test", "synthetic", {}, {"eval_steps_dataset_index": [9]},
                                            {}, pd.DataFrame([dict(diag, profit=profit)]), pd.DataFrame(),
                                            baseline=baseline, analytic_control=reference)
                self.assertEqual(board["greedy"]["analytic_comparison"], label)
                self.assertEqual(board["greedy"]["observed_net_minus_analytic_eur"], difference)
