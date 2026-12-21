"""Seed-stream and facade contracts for the optimizer strategy split."""
import pickle
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch, sentinel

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


class MilpFacadeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = OptConfig(max_tickets_per_draw=1, shortlist_m=2, beam=8, quiet=True)
        grid = two_candidates()
        self.engine = fit_engine(self.cfg, grid[grid.dataset_index <= 4])
        self.shortlists = self.engine.build_shortlists_for_step(grid[grid.dataset_index == 5], 2)
        self.pool = self.engine.build_ticket_pool_beam(self.shortlists, beam=8)[:1]
        self.assertEqual(len(self.pool), 1)
        self.limits = dict(max_tickets=1, max_overlap_k=7, hit_threshold=3)

    def test_flag_or_missing_backend_uses_greedy(self):
        expected = strategies.select_portfolio_greedy(
            self.cfg, self.engine, self.pool, self.shortlists, **self.limits,
        )
        disabled = SimpleNamespace(LpProblem=Mock(side_effect=AssertionError("solver was disabled")),
                                   LpMaximize=sentinel.maximize)
        for enabled, backend in ((False, disabled), (True, None)):
            with self.subTest(enabled=enabled), patch.multiple(strategies, HAS_PULP=enabled, pulp=backend):
                actual = strategies.select_milp_sum_q(
                    self.cfg, self.engine, self.pool, self.shortlists, **self.limits,
                )
                self.assertEqual(actual, expected)
        disabled.LpProblem.assert_not_called()

    def test_replaced_backend_constructs_and_solves_the_problem(self):
        problem = Mock()
        problem.__iadd__ = Mock(return_value=problem)
        variable = Mock()
        variable.value.return_value = 1.0
        backend = SimpleNamespace(
            LpMaximize=sentinel.maximize, LpBinary=sentinel.binary,
            LpProblem=Mock(return_value=problem), LpVariable=Mock(return_value=variable),
            lpSum=Mock(return_value=0), PULP_CBC_CMD=Mock(return_value=sentinel.solver),
        )
        with patch.multiple(strategies, HAS_PULP=True, pulp=backend):
            tickets, _, _ = strategies.select_milp_sum_q(
                self.cfg, self.engine, self.pool, self.shortlists, **self.limits,
            )

        self.assertEqual(tickets, [self.pool[0][0]])
        backend.LpProblem.assert_called_once_with("ticket_select", sentinel.maximize)
        backend.LpVariable.assert_called_once_with("x_0", cat=sentinel.binary)
        backend.PULP_CBC_CMD.assert_called_once_with(msg=False)
        problem.solve.assert_called_once_with(sentinel.solver)
        variable.value.assert_called_once_with()
