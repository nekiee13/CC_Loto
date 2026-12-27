"""Synthetic single-origin checks for the exploratory forecast studies."""

import unittest

from dynamix.study_score import origin_loss


class StudyScoreTests(unittest.TestCase):
    def setUp(self):
        self.truth = dict(zip(
            ("TS_1", "TS_2", "TS_3", "TS_4", "TS_5", "TS_6", "TS_7"),
            (2, 4, 7, 9, 12, 2, 5),
        ))

    def test_position_weights_and_unclipped_fractional_forecasts(self):
        self.assertEqual(origin_loss(self.truth, self.truth), 0)
        forecasts = dict(reversed(self.truth.items()))
        forecasts.update(TS_1=-20.5, TS_7=25)
        self.assertAlmostEqual(origin_loss(self.truth, forecasts), (0.5 + 2) / 7)

    def test_each_position_has_equal_weight_at_its_own_span(self):
        for column, span in zip(self.truth, (45, 45, 45, 45, 45, 10, 10)):
            with self.subTest(column=column):
                points = self.truth | {column: self.truth[column] - span}
                self.assertEqual(origin_loss(self.truth, points), 1 / 7)

    def test_incomplete_or_extra_panel_is_rejected_without_disclosing_keys(self):
        for altered in ({"SYNTHETIC_PRIVATE_KEY": 7}, self.truth | {"SYNTHETIC_PRIVATE_KEY": 7}):
            for args in ((altered, self.truth), (self.truth, altered)):
                with self.assertRaisesRegex(ValueError, "^Both panels must contain exactly the seven study positions.$"):
                    origin_loss(*args)

    def test_invalid_points_fail_without_echoing_input(self):
        for bad in (None, True, "SYNTHETIC_PRIVATE_VALUE", float("nan"), float("inf"), 10 ** 400):
            altered = self.truth | {"TS_6": bad}
            for args in ((altered, self.truth), (self.truth, altered)):
                with self.assertRaises(ValueError) as failure:
                    origin_loss(*args)
                self.assertIn(str(failure.exception), (
                    "Expected a finite numeric point.", "Point exceeds the supported numeric range.",
                ))

    def test_truth_must_be_an_ordered_legal_draw(self):
        for changes in ({"TS_3": 6.5}, {"TS_4": 7}, {"TS_7": 2}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                origin_loss(self.truth | changes, self.truth)

    def test_domain_bounds_apply_to_truth_even_when_draw_order_is_valid(self):
        for column, value in (("TS_1", 0), ("TS_5", 51), ("TS_6", 0), ("TS_7", 13)):
            with self.subTest(column=column, value=value):
                with self.assertRaisesRegex(ValueError, r"^Truth falls outside its ordered-position domain\.$"):
                    origin_loss(self.truth | {column: value}, self.truth)
