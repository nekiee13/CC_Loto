from dataclasses import replace
import unittest
from unittest.mock import patch

import pandas as pd

from opt.opt_config import OptConfig
from opt.opt_engine import ConditionalProbEngine
from opt.opt_features import build_truth_history_tables
from opt.opt_strategies import run_bandit, run_evolutionary, run_greedy, run_milp


def two_candidates():
    """Fixed predictions. Both possible outcome tickets are valid lottery draws."""
    rows = []
    for draw in range(1, 8):
        for pos, ts in enumerate(OptConfig().ts_list):
            low = 2 + 6 * pos if pos < 5 else 2 + 5 * (pos - 5)
            high = low + 2
            for model, value in (("low", low), ("high", high)):
                truth = low if draw % 2 else high
                rows.append(dict(dataset_index=draw, ts=ts, model=model, rounding_id=1,
                                 pred=float(value), rounded=value, true=truth,
                                 abs_err=float(abs(value - truth)), hit=int(value == truth)))
    return pd.DataFrame(rows)


def swap_outcome(grid, draw):
    swapped = grid.copy()
    mask = swapped.dataset_index == draw
    step = swapped.loc[mask]
    opposite = step[step.hit == 0].set_index("ts").rounded
    swapped.loc[mask, "true"] = step.ts.map(opposite)
    swapped.loc[mask, "abs_err"] = (step.pred - swapped.loc[mask, "true"]).abs()
    swapped.loc[mask, "hit"] = step.rounded.eq(swapped.loc[mask, "true"]).astype(int)
    return swapped


def fit_engine(cfg, train):
    ids = sorted(train.dataset_index.unique().tolist())
    engine = ConditionalProbEngine(cfg, build_truth_history_tables(train, cfg.ts_list, ids))
    engine.fit_on_train(train, ids)
    return engine


def set_truth(grid, draw, ticket):
    grid = grid.copy()
    mask = grid.dataset_index == draw
    labels = grid.loc[mask, "ts"].map(dict(zip(OptConfig().ts_list, ticket)))
    grid.loc[mask, "true"] = labels
    grid.loc[mask, "hit"] = grid.loc[mask, "rounded"].eq(labels).astype(int)
    grid.loc[mask, "abs_err"] = (grid.loc[mask, "pred"] - labels).abs()
    return grid


class SelectionInformation(unittest.TestCase):
    def test_candidate_probabilities_and_selection_survive_row_permutation(self):
        cfg = replace(OptConfig(), max_tickets_per_draw=2, shortlist_m=2, beam=25, quiet=True)
        grid = two_candidates()
        engine = fit_engine(cfg, grid[grid.dataset_index <= 4])
        self.assertEqual(set(engine.feature_cols), {
            "consensus_count", "freq_global_bin", "freq_ts_bin", "gap_global_bin", "gap_ts_bin",
            "parity", "low_high", "pred_minus_rounded", "pred_minus_rounded_abs",
        })
        reference = grid[grid.dataset_index == 5]
        permuted = reference.iloc[::-1].reset_index(drop=True)
        observations = []
        predict = engine._predict_candidate_p
        def capture(frame):
            scores = predict(frame)
            observations.append(dict(zip(zip(frame.ts, frame.model, frame.rounding_id), scores)))
            return scores
        with patch.object(engine, "_predict_candidate_p", side_effect=capture):
            choices = [engine.build_shortlists_for_step(frame, 2) for frame in (reference, permuted)]
        self.assertEqual(observations[0], observations[1])
        self.assertEqual(choices[0], choices[1])
        outcomes = [run_greedy(cfg, "case", {}, frame, engine, [5]).diag_rows[0]
                    for frame in (reference, permuted)]
        self.assertEqual(outcomes[0]["tickets"], outcomes[1]["tickets"])
        self.assertEqual(outcomes[0]["q_any"], outcomes[1]["q_any"])

    def test_blind_shortlists_and_tickets_then_realized_economics(self):
        cfg = OptConfig(validation="walk-forward", fold_train_size=4, fold_eval_size=2,
                        max_tickets_per_draw=1, shortlist_m=1, beam=2, seed=3, quiet=True)
        grid = two_candidates()
        other = swap_outcome(grid, 5)
        later = swap_outcome(grid, 6)
        engine = fit_engine(cfg, grid[grid.dataset_index <= 4])
        choices = [engine.build_shortlists_for_step(g[g.dataset_index == 5], 1) for g in (grid, other)]
        self.assertEqual(choices[0], choices[1])
        for strategy in (run_greedy, run_milp, run_bandit):
            with self.subTest(strategy=strategy.__name__):
                original, swapped, future = [
                    strategy(cfg, "case", {}, g, engine, [5, 6]).diag_rows for g in (grid, other, later)
                ]
                self.assertEqual(original[0], future[0])
                self.assertEqual(original[0]["tickets"], swapped[0]["tickets"])
                self.assertNotEqual(original[0]["profit"], swapped[0]["profit"])
                self.assertEqual(original[1]["tickets"], future[1]["tickets"])
                if strategy is run_bandit:
                    self.assertEqual(original[0]["arm"], swapped[0]["arm"])
                    self.assertNotEqual(original[1]["arm"], swapped[1]["arm"])
        with patch("opt.opt_strategies.HAS_PULP", False):
            milp = run_milp(cfg, "case", {}, grid, engine, [5]).diag_rows[0]
            greedy = run_greedy(cfg, "case", {}, grid, engine, [5]).diag_rows[0]
            self.assertEqual(milp["optimizer"], "milp")
            self.assertEqual(milp["tickets"], greedy["tickets"])

    def test_train_tuned_evo_keeps_winner_and_rescores_eval(self):
        cfg = OptConfig(validation="walk-forward", fold_train_size=4, fold_eval_size=2,
                        max_tickets_per_draw=2, max_overlap_k=7, beam=25, shortlist_m=2,
                        evo_pop_size=2, evo_generations=1, quiet=True)
        grid = set_truth(two_candidates(), 5, [40, 41, 42, 43, 44, 11, 12])
        engine = fit_engine(cfg, grid[grid.dataset_index <= 4])
        outcomes = []
        from opt import opt_strategies
        evaluate = opt_strategies._eval_params_over_eval
        for ticket in ([2, 8, 14, 20, 26, 2, 9], [2, 8, 16, 22, 28, 2, 9]):
            with patch.object(opt_strategies, "_eval_params_over_eval", wraps=evaluate) as calls:
                result = run_evolutionary(cfg, "case", {}, set_truth(grid, 6, ticket), engine,
                                          [5, 6], [1, 2, 3, 4])
                for call in calls.call_args_list[:-1]:
                    frame, ids = call.args[2:4]
                    self.assertEqual(set(frame.dataset_index), {1, 2, 3, 4})
                    self.assertEqual(ids, [1, 2, 3, 4])
                self.assertEqual(calls.call_args_list[-1].args[3], [5, 6])
                self.assertEqual(result.summary["fitness_scope"], "TRAIN")
                outcomes.append(result)
        a, b = outcomes
        self.assertEqual(a.summary["best_params"], b.summary["best_params"])
        self.assertEqual(a.summary["best_fitness"], b.summary["best_fitness"])
        self.assertEqual(a.diag_rows[0], b.diag_rows[0])
        self.assertEqual(a.diag_rows[1]["tickets"], b.diag_rows[1]["tickets"])
        self.assertNotEqual(a.diag_rows[1]["profit"], b.diag_rows[1]["profit"])

    def test_single_split_error_swap_freezes_tickets(self):
        cfg = replace(OptConfig(), max_tickets_per_draw=1, shortlist_m=1, beam=2, quiet=True)
        grid = two_candidates()
        other = swap_outcome(grid, 5)
        engine = fit_engine(cfg, grid[grid.dataset_index <= 4])
        diagnostics = [run_greedy(cfg, "case", {}, g, engine, [5]).diag_rows[0] for g in (grid, other)]
        self.assertEqual(diagnostics[0]["tickets"], diagnostics[1]["tickets"])
        self.assertEqual(sum(row["realized_max_hits"] for row in diagnostics), len(cfg.ts_list))
        self.assertNotEqual(diagnostics[0]["profit"], diagnostics[1]["profit"])

    def test_single_split_genome_fixed_before_later_outcome(self):
        cfg = replace(OptConfig(), max_tickets_per_draw=2, max_overlap_k=7, beam=25,
                      shortlist_m=2, evo_pop_size=2, evo_generations=1, quiet=True)
        grid = set_truth(two_candidates(), 5, [40, 41, 42, 43, 44, 11, 12])
        engine = fit_engine(cfg, grid[grid.dataset_index <= 4])
        winners = []
        for ticket in ([2, 8, 14, 20, 26, 2, 9], [2, 8, 16, 22, 28, 2, 9]):
            result = run_evolutionary(cfg, "case", {}, set_truth(grid, 6, ticket),
                                      engine, [5, 6], [1, 2, 3, 4])
            winners.append(result.summary["best_params"])
        self.assertEqual(winners[0], winners[1])
