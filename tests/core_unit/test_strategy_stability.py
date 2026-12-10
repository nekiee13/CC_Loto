import math
import unittest

from opt.opt_stability import _fold_evidence, collect_fold_evidence, evaluate_strategies


def fold_row(fold=1, strategy="greedy", **changes):
    row = dict(fold=fold, strategy=strategy, included=True, exposure="matched",
               sample_status="valid", planned_draws=10, evaluated_draws=10, edge_eur=4.,
               edge_eur_ci_low=1., edge_eur_ci_high=11., calibration_available=True, qany_ece=.05)
    return dict(row, **changes)


class VoteEvidence(unittest.TestCase):
    def test_inclusive_calibration_threshold(self):
        for measured, passes in [(.125, True), (math.nextafter(.125, 1.), False)]:
            with self.subTest(measured=measured):
                rows = [fold_row(i, qany_ece=measured) for i in (1, 2)]
                report = evaluate_strategies(rows, [1, 2], ["greedy"], max_width_per_draw=1., max_ece=.125)
                candidate, = report["candidates"]
                self.assertEqual(candidate["gates"]["calibration"]["passed"], passes)
                self.assertEqual(candidate["eligible"], passes)
                self.assertTrue(candidate["gates"]["stability"]["passed"])
                self.assertTrue(candidate["gates"]["ci_majority"]["passed"])

    def test_components_order_and_calibration_penalty(self):
        cases = {"stable": [4., 4., 4.], "variable": [-2., 4., 10.], "negative": [-4.] * 3}
        rows = [fold_row(fold, name, edge_eur=edge, edge_eur_ci_low=edge-1, edge_eur_ci_high=edge+1)
                for name, edges in cases.items() for fold, edge in enumerate(edges, 1)]
        def evaluate(rows, names):
            return evaluate_strategies(rows, [3, 1, 2], names, max_width_per_draw=1., max_ece=.10)
        report = evaluate(rows, cases)
        self.assertEqual(report, evaluate(list(reversed(rows)), reversed(cases)))
        scores = {c["strategy"]: c["score"] for c in report["candidates"]}
        self.assertAlmostEqual(scores["stable"], 2/7 - .05)
        self.assertAlmostEqual(scores["negative"], -2/7 - .05)
        values = [-1/6, 2/7, .5]
        center = sum(values)/3
        deviation = math.sqrt(sum((v-center)**2 for v in values)/3)
        self.assertAlmostEqual(scores["variable"], center - .5*deviation - .05)
        self.assertGreater(scores["stable"], scores["variable"])
        self.assertGreater(scores["variable"], scores["negative"])
        worse = evaluate([dict(row, qany_ece=.08) for row in rows], cases)
        for candidate in worse["candidates"]:
            self.assertAlmostEqual(candidate["score"], scores[candidate["strategy"]] - .03)

    def test_unique_and_tied_leaders_use_unrounded_eligible_scores(self):
        rows = [fold_row(fold, name) for name in ("greedy", "milp") for fold in (1, 2)]
        def report(rows):
            return evaluate_strategies(rows, [1, 2], ["greedy", "milp"], max_width_per_draw=1., max_ece=.1)
        self.assertEqual(report(rows)["recommended_strategies"], ["greedy", "milp"])
        rows[-1]["edge_eur"] += 1e-10
        self.assertEqual(report(rows)["recommended_strategies"], ["milp"])
        # A more profitable candidate with wide intervals loses eligibility.
        for row in rows[2:]:
            row.update(edge_eur=40., edge_eur_ci_low=1., edge_eur_ci_high=80.)
        self.assertEqual(report(rows)["recommended_strategies"], ["greedy"])
        self.assertEqual(report(rows[1:])["status"], "none")

    def test_floor_extremes_coverage_and_strict_majority(self):
        def evaluate(rows, planned):
            return evaluate_strategies(rows, planned, ["greedy"], max_width_per_draw=1.,
                                       max_ece=.1)["candidates"][0]
        rows = [fold_row(i, edge_eur=2., planned_draws=18, evaluated_draws=18,
                         edge_eur_ci_low=1., edge_eur_ci_high=3., qany_ece=.1) for i in (1, 2)]
        self.assertFalse(evaluate(rows, [1, 2])["gates"]["stability"]["passed"])
        self.assertTrue(evaluate([dict(r, qany_ece=.09) for r in rows], [1, 2])["eligible"])
        for planned, subset in [([], []), ([1], rows[:1]), ([1, 2, 3, 4, 5], rows)]:
            c = evaluate(subset, planned)
            self.assertFalse(c["eligible"])
            self.assertIsNone(c["score"])
            self.assertFalse(c["gates"]["ci_majority"]["passed"])
        tie = evaluate([rows[0], dict(rows[1], edge_eur_ci_low=0.)], [1, 2])
        self.assertFalse(tie["gates"]["ci_majority"]["passed"])
        extreme = evaluate([dict(r, edge_eur=v) for r,v in zip(rows,[1.7e308,-1.7e308])], [1, 2])
        self.assertAlmostEqual(extreme["score"], -.6)
        jackpot = evaluate([fold_row(1, edge_eur=1e6, edge_eur_ci_low=999998., edge_eur_ci_high=1000002.),
                            fold_row(2, edge_eur=-4., edge_eur_ci_low=-5., edge_eur_ci_high=-3.),
                            fold_row(3, edge_eur=-4., edge_eur_ci_low=-5., edge_eur_ci_high=-3.)], [1, 2, 3])
        self.assertEqual(jackpot["positive_votes"], 1)
        self.assertFalse(jackpot["eligible"])
        for changes in (dict(edge_eur=math.nan), dict(qany_ece=math.inf), dict(calibration_available=False),
                        dict(exposure="mismatched"), dict(evaluated_draws=8)):
            self.assertIsNone(evaluate([rows[0], dict(rows[1], **changes)], [1, 2])["score"])

    def test_alignment_uses_planned_membership_and_reports_missing_rows(self):
        rows = [fold_row(2, "greedy"), fold_row(1, "bandit", edge_eur=-5.,
                                                edge_eur_ci_low=-10., edge_eur_ci_high=-1.)]
        evidence = collect_fold_evidence(rows, [1, 2], ["bandit", "greedy"], 1.)
        self.assertEqual(evidence, collect_fold_evidence(reversed(rows), [2, 1], ["greedy", "bandit"], 1.))
        self.assertEqual([r["edge_eur"] for r in evidence["greedy"]], [None, 4.])
        self.assertEqual([r["edge_eur"] for r in evidence["bandit"]], [-5., None])
        self.assertIn("absent", evidence["bandit"][1]["exclusion_reason"])
        for duplicate in (rows + rows, [fold_row(3)], [fold_row(strategy="evolutionary")]):
            with self.assertRaisesRegex(ValueError, "duplicate|unplanned"):
                collect_fold_evidence(duplicate, [1, 2], ["bandit", "greedy"], 1.)

    def test_vote_uses_interval_quality_independently_of_verdict_or_calibration(self):
        for changes, vote in [
                ({}, True), (dict(verdict="UNCERTAIN", calibration_available=False), True),
                (dict(verdict="WEAK_EDGE", qany_ece=.9), True),
                (dict(edge_eur_ci_low=0.), False), (dict(edge_eur_ci_low=None), False),
                (dict(edge_eur_ci_high=math.inf), False), (dict(edge_eur_ci_high=1.), False),
                (dict(edge_eur_ci_high=0.), False), (dict(edge_eur_ci_high=11.00001), False),
                (dict(planned_draws=8, evaluated_draws=8, edge_eur_ci_low=2., edge_eur_ci_high=4.), False),
                (dict(exposure="mismatched"), False), (dict(sample_status="invalid"), False),
                (dict(evaluated_draws=9), False), (dict(included=False), False)]:
            with self.subTest(changes=changes):
                evidence = _fold_evidence(1, fold_row(**changes), 1.)
                self.assertEqual(evidence["positive_vote"], vote)
                self.assertEqual(bool(evidence["interval_reason"] or evidence["exclusion_reason"]), not vote)

    def test_calibration_flag_and_finite_interval(self):
        for value in (None, float("nan"), -0.01, 1.01):
            with self.subTest(value=value):
                self.assertIsNone(_fold_evidence(1, fold_row(qany_ece=value), 1.)["ece"])
        self.assertIsNone(_fold_evidence(1, fold_row(qany_ece=0., calibration_available=False), 1.)["ece"])
        self.assertEqual(_fold_evidence(1, fold_row(qany_ece=0.), 1.)["ece"], 0.)
