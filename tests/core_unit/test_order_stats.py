import itertools
import unittest

import numpy as np

from dynamix.order_stats import mean, mode, pmf, quantile


class OrderStatistics(unittest.TestCase):
    def test_six_draw_oracle(self):
        draws = np.array(list(itertools.combinations(range(1, 5), 2)))
        for k in (1, 2):
            counts = np.bincount(draws[:, k - 1], minlength=5)[1:]
            np.testing.assert_array_equal(pmf(k, 4, 2), counts / 6)
            self.assertEqual(mean(k, 4, 2), draws[:, k - 1].mean())
            self.assertEqual(mode(k, 4, 2), counts.argmax() + 1)
        self.assertEqual(quantile(1, 4, 2, .5), 1)
        self.assertEqual(quantile(1, 4, 2, .50001), 2)

    def test_seven_positions_and_independent_monte_carlo_cdfs(self):
        rng = np.random.default_rng(15002)
        for N, m in ((50, 5), (12, 2)):
            # Ranks of independent continuous uniforms produce a uniform subset.
            draws = np.sort(np.argsort(rng.random((40000, N)), axis=1)[:, :m] + 1, axis=1)
            for k in range(1, m + 1):
                with self.subTest(N=N, k=k):
                    p = pmf(k, N, m)
                    support = np.arange(k, N - m + k + 1)
                    np.testing.assert_array_equal(np.flatnonzero(p) + 1, support)
                    self.assertAlmostEqual(p.sum(), 1, delta=1e-14)
                    self.assertAlmostEqual(p @ np.arange(1, N + 1), mean(k, N, m), delta=1e-12)
                    self.assertEqual(mean(k, N, m), k * (N + 1) / (m + 1))
                    self.assertEqual(quantile(k, N, m, 0), support[0])
                    self.assertEqual(quantile(k, N, m, 1), support[-1])
                    empirical = np.bincount(draws[:, k - 1], minlength=N + 1)[1:] / len(draws)
                    self.assertLess(np.abs(empirical.cumsum() - p.cumsum()).max(), .015)

    def test_ties_boundaries_and_invalid_inputs(self):
        p = pmf(3, 50, 5)
        np.testing.assert_array_equal(np.flatnonzero(p == p.max()) + 1, [25, 26])
        self.assertEqual(mode(3, 50, 5), 25)
        self.assertEqual(mean(3, 50, 5), 25.5)
        self.assertEqual(mode(1, 12, 1), 1)
        np.testing.assert_array_equal(pmf(2, 3, 3), [0, 1, 0])
        for args in ((0, 4, 2), (3, 4, 2), (1, 2, 3), (True, 4, 2), (1, 4., 2)):
            for fun in (pmf, mean, mode):
                with self.assertRaises(ValueError):
                    fun(*args)
            with self.assertRaises(ValueError):
                quantile(*args, .5)
        for q in (-.1, 1.1, np.nan, True, "0.5"):
            with self.assertRaises(ValueError):
                quantile(1, 4, 2, q)
