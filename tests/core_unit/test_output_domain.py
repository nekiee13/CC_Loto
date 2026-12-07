import subprocess
import sys
import unittest
from pathlib import Path

from dynamix import constants, domain
from dynamix.lottery_rules import validate_truth_value


class OutputDomainTests(unittest.TestCase):
    def test_pure_source_import(self):
        src = Path(__file__).resolve().parents[2] / "src"
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from dynamix import domain
assert domain.round_clamp_ball("TS_1", 50) == 50
assert not set(sys.modules).intersection(
    {"numpy", "pandas", "tkinter", "streamlit", "torch", "darts", "dynamix.constants"}
)
"""
        subprocess.run([sys.executable, "-ISB", "-c", script, str(src)], check=True)

    def test_all_series_and_endpoints(self):
        self.assertIs(constants.TS_VALUE_DOMAINS, domain.TS_VALUE_DOMAINS)
        expected = dict.fromkeys(("TS_1", "TS_2", "TS_3", "TS_4", "TS_5"), (1, 50))
        expected.update(dict.fromkeys(("TS_6", "TS_7"), (1, 12)))
        self.assertEqual(domain.TS_VALUE_DOMAINS, expected)
        for ts, (low, high) in expected.items():
            for value, ball in ((-100, low), (low, low), (high, high), (high + 100, high), ("2.5", 3)):
                with self.subTest(ts=ts, value=value):
                    self.assertEqual(domain.round_clamp_ball(ts, value), ball)
            self.assertEqual(domain.clamp(ts, 2.5), 2.5)

    def test_rounding_and_unknown_series(self):
        self.assertEqual(domain.round_half_up(-2.5), -3)
        self.assertEqual(domain.round_half_up(2.499), 2)
        self.assertEqual(domain.round_clamp_ball("other", 123.6), 124)

    def test_out_of_float_range_is_missing_without_expanding_digits(self):
        src = Path(__file__).resolve().parents[2] / "src"
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from dynamix.domain import round_half_up, round_clamp_ball
for value in ("1e999999999", "-1e999999999", "9e308"):
    assert round_half_up(value) is None
    assert round_clamp_ball("unknown", value) is None
    assert round_clamp_ball("TS_1", value) is None
assert round_half_up("1e-999999999") == 0
"""
        subprocess.run([sys.executable, "-ISB", "-c", script, str(src)], timeout=5, check=True)

    def test_missing(self):
        for value in (None, float("nan"), float("inf"), float("-inf"), "missing", object()):
            with self.subTest(value=value):
                self.assertIsNone(domain.round_half_up(value))
                self.assertIsNone(domain.clamp("TS_1", value))
                self.assertIsNone(domain.round_clamp_ball("TS_7", value))

    def test_display_endpoints_are_invalid_historical_truth(self):
        for ts, value in (("TS_1", 50), ("TS_6", 12)):
            self.assertEqual(domain.round_clamp_ball(ts, value), value)
            with self.assertRaisesRegex(ValueError, ts):
                validate_truth_value(value, ts)
