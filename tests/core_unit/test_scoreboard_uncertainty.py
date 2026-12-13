import subprocess
import sys
import unittest
from pathlib import Path

from opt.opt_uncertainty import bootstrap_intervals, classify_edge


def draws(profits, successes):
    return [dict(optimizer="greedy", dataset_index=i, profit=p, success_ge_H=y,
                 tickets_count=k, hit_threshold=h)
            for i, (p, y, k, h) in enumerate(zip(profits, successes, (1, 4, 2), (3, 2, 4)))]


class DrawBootstrapTests(unittest.TestCase):
    def test_verdict_precedence(self):
        for low, high, n, same, ece, expected in (
            (None,None,10,True,.05,"UNCERTAIN"), (2,1,10,True,.05,"UNCERTAIN"),
            (-1,5,10,False,.05,"UNCERTAIN"), (1,1,1,True,.05,"UNCERTAIN"),
            (-4,-1,2,True,None,"NO_EDGE"), (-1,0,2,True,.05,"NO_EDGE"),
            (0,10,2,True,.05,"NO_EDGE"), (-1,100,2,True,.05,"NO_EDGE"),
            (1,1,10,True,0,"UNCERTAIN"), (1,2,9,True,0,"UNCERTAIN"),
            (1,11.00001,10,True,0,"UNCERTAIN"), (1,11,10,True,None,"UNCERTAIN"),
            (1,11,10,True,.10,"ROBUST_EDGE"), (1,11,10,True,.100001,"WEAK_EDGE"),
        ):
            with self.subTest(low=low, high=high, draws=n, exposure=same, ece=ece):
                label, _ = classify_edge(low, high, draws=n, exposure="matched" if same else "mismatched",
                                         ece=ece, sample_status="valid")
                self.assertEqual(label, expected)
        label, _ = classify_edge(-1, 5, draws=10, exposure="matched", ece=0, sample_status="invalid")
        self.assertEqual(label, "UNCERTAIN")

    def test_seeded_portfolio_resampling(self):
        rows = draws([1, 3, 9], [0, 1, 1])
        def estimate():
            return bootstrap_intervals(rows, control_rows=[dict(dataset_index=i, profit=-2) for i in range(3)], seed=42, resamples=4)
        ci = estimate()
        self.assertEqual(ci, estimate())
        # Draw indices 021, 112, 020, 012 give sorted nets 11,13,13,15
        # and success fractions 1/3,2/3,2/3,1. Each draw weighs one.
        for key, expected in {
            "net_eur_ci_low": 11.15, "net_eur_ci_high": 14.85,
            "edge_eur_ci_low": 17.15, "edge_eur_ci_high": 20.85,
            "realized_rate_ci_low": 1.075 / 3, "realized_rate_ci_high": .975,
        }.items():
            self.assertAlmostEqual(ci[key], expected, msg=key)

    def test_control_variation_is_paired_by_id(self):
        rows = draws([1, 3, 9], [0, 1, 1])
        control = list(reversed(rows))
        same = bootstrap_intervals(rows, control_rows=control, seed=42)
        self.assertEqual((same["edge_eur_ci_low"], same["edge_eur_ci_high"]), (0, 0))
        changed = [dict(r, profit=p) for r, p in zip(control, [1, 3, 9])]
        ci = bootstrap_intervals(rows, control_rows=changed, seed=42)
        self.assertLess(ci["edge_eur_ci_low"], 0)
        self.assertGreater(ci["edge_eur_ci_high"], 0)
        for incomplete in (control[:-1], control + control[:1], control + [dict(control[0], dataset_index=99)]):
            ci = bootstrap_intervals(rows, control_rows=incomplete, seed=42)
            self.assertIsNone(ci["edge_eur_ci_low"])
            self.assertIsNotNone(ci["net_eur_ci_low"])

    def test_point_outside_raw_percentiles(self):
        ci = bootstrap_intervals(draws([0, 0, 9], [0, 0, 1]), seed=4, resamples=2)
        # Raw replicate totals 27 and 18, raw lower percentile 18.225.
        self.assertEqual(ci["net_eur_ci_low"], 9)
        self.assertAlmostEqual(ci["net_eur_ci_high"], 26.775)
        self.assertEqual(ci["realized_rate_ci_low"], 1 / 3)
        self.assertLessEqual(ci["realized_rate_ci_high"], 1)

    def test_one_empty_and_missing_control(self):
        ci = bootstrap_intervals(draws([0], [1]), seed=0)
        for side in ("low", "high"):
            self.assertEqual(ci[f"net_eur_ci_{side}"], 0)
            self.assertEqual(ci[f"realized_rate_ci_{side}"], 1)
            self.assertIsNone(ci[f"edge_eur_ci_{side}"])
        self.assertTrue(all(v is None for v in bootstrap_intervals([], seed=0).values()))

    def test_invalid_inputs(self):
        rows = draws([2, 3], [0, 1])
        for change in ({"optimizer": "bandit"}, {"dataset_index": 0}, {"profit": None},
                       {"profit": float("inf")}, {"success_ge_H": 2}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                bootstrap_intervals([rows[0], dict(rows[1], **change)], seed=1)
        for invalid in (0, True, 1.5):
            with self.assertRaises(ValueError):
                bootstrap_intervals(rows, seed=1, resamples=invalid)

    def test_import_has_no_optional_dependencies(self):
        root = Path(__file__).resolve().parents[2]
        script = """
import sys
from pathlib import Path
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
forbidden = {'pandas', 'streamlit', 'pulp', 'scipy', 'sklearn', 'torch', 'darts', 'tkinter'}
class Guard:
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] in forbidden:
            raise AssertionError(fullname)
sys.meta_path.insert(0, Guard())
from opt import opt_uncertainty
assert Path(opt_uncertainty.__file__).resolve() == root / 'opt' / 'opt_uncertainty.py'
assert not forbidden.intersection(sys.modules)
"""
        result = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(root)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
