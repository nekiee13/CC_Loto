# -----------------------
# tests/optimization/test_baseline.py
# -----------------------
"""
E1.2 — random-ticket control baseline.

Why: "net EUR" is meaningless without a control. A seeded random portfolio drawn from the same
per-position observed-value distribution is scored on the same EVAL draws as the strategy. These tests pin determinism, that samples stay inside the observed pools, and that the
aggregate reuses the E1.1 economics.
"""
from __future__ import annotations

from unittest.mock import patch
import random
import unittest
from dataclasses import replace

import numpy as np

from opt.opt_config import OptConfig
from opt.opt_strategies import (
    baseline_distribution,
    compute_portfolio_economics,
    evaluation_truth,
    random_ticket_baseline,
    sample_random_ticket,
)


def _pools() -> dict:
    # Frequency-weighted observed pools (duplicates encode empirical frequency).
    return {
        "TS_1": [1, 2, 2, 3],
        "TS_2": [10, 11, 12],
        "TS_3": [7, 7, 8],
    }


def _truths(count):
    return {i: (2, 11, 7) for i in range(count)}


def _cfg() -> OptConfig:
    return OptConfig(ts_list=["TS_1", "TS_2", "TS_3"], ticket_cost_eur=2.0)


class TestRandomTicketBaseline(unittest.TestCase):
    def test_seeded_portfolios_survive_truth_change(self):
        cfg = _cfg()
        pools = _pools()
        rng = random.Random(123)
        expected = []
        for _ in range(2):
            sample_random_ticket(rng, pools, cfg.ts_list)
            expected.append([sample_random_ticket(rng, pools, cfg.ts_list)])
        for truth, gross in ((expected[0][0], 10), ((99, 99, 99), 0)):
            with patch("opt.opt_strategies.compute_portfolio_economics", wraps=compute_portfolio_economics) as scorer:
                actual = random_ticket_baseline(cfg, pools, seed=123, n_tickets=1,
                                                eval_truth={37: truth, 52: (99, 99, 99)})
            self.assertEqual([call.args[0] for call in scorer.call_args_list], expected)
            self.assertEqual(actual["observations"], [dict(dataset_index=37, profit=gross - 2),
                                                       dict(dataset_index=52, profit=-2)])

    def test_eval_truth_requires_complete_consistent_labels(self):
        import pandas as pd
        frame = pd.DataFrame([(i, ts, i) for i in [3, 5] for ts in _cfg().ts_list],
                             columns=["dataset_index", "ts", "true"])
        repeated = pd.concat([frame, frame])
        self.assertEqual(list(evaluation_truth(repeated, _cfg().ts_list, [5, 3]).items()),
                         [(5, (5, 5, 5)), (3, (3, 3, 3))])
        for bad in (frame.iloc[1:], pd.concat([frame, frame.iloc[:1].assign(true=8)]),
                    pd.concat([frame, frame.iloc[:1].assign(true=float("nan"))])):
            with self.assertRaisesRegex(ValueError, "EVAL draw"):
                evaluation_truth(bad, _cfg().ts_list, [3, 5])

    def test_seed_population_agrees_with_individual_controls(self) -> None:
        for count in (1, 7):
            cfg = replace(_cfg(), baseline_seeds=count, max_tickets_per_draw=3)
            expected = [random_ticket_baseline(cfg, _pools(), seed=i, n_tickets=3,
                                                eval_truth=_truths(8))["net_eur"] for i in range(count)]
            result = baseline_distribution(cfg, _pools(), eval_truth=_truths(8))
            self.assertEqual(result["net_eur_by_seed"], expected)
            self.assertEqual(result["n_seeds"], count)
            for key, value in zip(("p5", "p50", "p95"), np.percentile(expected, [5, 50, 95])):
                self.assertEqual(result[key], value)
            self.assertEqual(result, baseline_distribution(replace(cfg, seed=999),
                                                           _pools(), eval_truth=_truths(8)))

    def test_invalid_population(self) -> None:
        for count in (True, 0, -1, 2.5):
            with self.subTest(count=count), self.assertRaises(ValueError):
                replace(_cfg(), baseline_seeds=count)

    def test_baseline_is_deterministic_under_seed(self) -> None:
        pools, ts_list = _pools(), ["TS_1", "TS_2", "TS_3"]
        # Sampler is reproducible given the same seed.
        r1, r2 = random.Random(7), random.Random(7)
        seq1 = [sample_random_ticket(r1, pools, ts_list) for _ in range(5)]
        seq2 = [sample_random_ticket(r2, pools, ts_list) for _ in range(5)]
        self.assertEqual(seq1, seq2)
        # And the whole aggregate is reproducible.
        cfg = _cfg()
        a = random_ticket_baseline(cfg, pools, seed=42, n_tickets=3, eval_truth=_truths(8))
        b = random_ticket_baseline(cfg, pools, seed=42, n_tickets=3, eval_truth=_truths(8))
        self.assertEqual(a, b)

    def test_baseline_values_within_observed_pools(self) -> None:
        pools, ts_list = _pools(), ["TS_1", "TS_2", "TS_3"]
        rng = random.Random(1)
        for _ in range(100):
            ticket = sample_random_ticket(rng, pools, ts_list)
            self.assertEqual(len(ticket), len(ts_list))
            for ts, value in zip(ts_list, ticket):
                self.assertIn(value, pools[ts])

    def test_baseline_economics_shape(self) -> None:
        cfg = _cfg()
        summary = random_ticket_baseline(cfg, _pools(), seed=3, n_tickets=2, eval_truth=_truths(10))
        for key in ("gross_eur", "cost_eur", "net_eur", "best_hits"):
            self.assertIn(key, summary)
        # Aggregated over draws: cost = n_draws * n_tickets * ticket_cost_eur.
        self.assertEqual(summary["cost_eur"], 10 * 2 * 2.0)
        self.assertEqual(summary["net_eur"], summary["gross_eur"] - summary["cost_eur"])
        self.assertEqual(summary["draws"], 10)


if __name__ == "__main__":
    unittest.main()
