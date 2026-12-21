"""Seed-stream contracts for the optimizer strategy split."""
import pickle
import unittest

from opt import opt_strategies as strategies
from opt.opt_config import OptConfig
from tests.optimization.test_walkforward_selection import fit_engine, set_truth, two_candidates


class StrategyStreamTests(unittest.TestCase):
    def setUp(self):
        self.cfg = OptConfig(seed=3, max_tickets_per_draw=2, shortlist_m=2,
                             max_overlap_k=7, beam=25, quiet=True)
        self.grid = set_truth(two_candidates(), 6, [40, 41, 42, 43, 44, 11, 12])
        self.train = [1, 2, 3, 4]
        self.held = [5, 6, 7]

    def test_partial_bandit_restores_posteriors_and_restarts_seed_stream(self):
        engine = fit_engine(self.cfg, self.grid[self.grid.dataset_index.isin(self.train)])
        partial = strategies.run_bandit(self.cfg, "case", {}, self.grid, engine, self.held[:1])
        state = pickle.loads(pickle.dumps(partial.state))
        resumed = strategies.run_bandit(self.cfg, "case", state, self.grid, engine, self.held)
        fresh = strategies.run_bandit(self.cfg, "case", {}, self.grid, engine, self.held)
        self.assertEqual(resumed.diag_rows[0], partial.diag_rows[0])
        self.assertEqual([row["arm"] for row in resumed.diag_rows],
                         ["E_k3_m10_b200_H4", "B_k2_m10_b200_H3", "D_k4_m12_b250_H3"])
        self.assertEqual([row["arm"] for row in fresh.diag_rows],
                         ["E_k3_m10_b200_H4", "D_k4_m12_b250_H3", "A_k3_m10_b200_H3"])

    def test_seeded_baseline_preserves_ticket_stream_and_eval_order(self):
        pools = strategies.build_value_pools_from_grid(self.grid, self.cfg.ts_list, self.train)
        truth = strategies.evaluation_truth(self.grid, self.cfg.ts_list, self.held)
        result = strategies.random_ticket_baseline(self.cfg, pools, seed=3, n_tickets=2, eval_truth=truth)
        self.assertEqual(result["observations"], [
            {"dataset_index": 5, "profit": 6.0},
            {"dataset_index": 6, "profit": -4.0},
            {"dataset_index": 7, "profit": 2046.0},
        ])
        self.assertEqual(result["best_hits_per_draw"], [3, 0, 5])
        self.assertEqual(result["net_eur"], 2048.0)

    def test_completed_prefix_keeps_both_saved_posteriors(self):
        engine = fit_engine(self.cfg, self.grid[self.grid.dataset_index.isin(self.train)])
        prefix = self.held[:1]
        partial = strategies.run_bandit(self.cfg, "case", {}, self.grid, engine, prefix)
        arm = partial.diag_rows[0]["arm"]
        checkpoint = partial.state["stages"]["bandit"]
        checkpoint["alpha"][arm] = 4.0
        checkpoint["beta"][arm] = 3.0

        serialized = pickle.dumps(partial.state)
        resumed = strategies.run_bandit(self.cfg, "case", pickle.loads(serialized), self.grid, engine, prefix)
        self.assertEqual(resumed.summary["final_arm_posteriors"][arm], {"alpha": 4.0, "beta": 3.0})
        self.assertEqual(resumed.diag_rows, partial.diag_rows)
