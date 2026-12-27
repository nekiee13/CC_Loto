"""One-step point loss for the seven-position 5/50 and 2/12 study panel."""

from collections.abc import Mapping
import math
from numbers import Real

from .lottery_rules import TRUTH_BOUNDS


def _finite_point(value: Real) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("Expected a finite numeric point.")
    try:
        point = float(value)
    except OverflowError:
        raise ValueError("Point exceeds the supported numeric range.") from None
    if not math.isfinite(point):
        raise ValueError("Expected a finite numeric point.")
    return point


def origin_loss(truth: Mapping[str, Real], forecast: Mapping[str, Real]) -> float:
    """Score one verified compatible-era draw. Forecasts are raw, unrounded points.

    The caller pairs the observations by date and verifies the draw-rule era.
    All seven positions have equal weight, irrespective of their legal spans.
    Error messages omit supplied names and values so callers can log failures.
    """
    if truth.keys() != TRUTH_BOUNDS.keys() or forecast.keys() != TRUTH_BOUNDS.keys():
        raise ValueError("Both panels must contain exactly the seven study positions.")

    scaled_errors = []
    previous_truth = None
    for column, (low, high) in TRUTH_BOUNDS.items():
        actual = _finite_point(truth[column])
        if not actual.is_integer() or not low <= actual <= high:
            raise ValueError("Truth falls outside its ordered-position domain.")
        if column == "TS_6":
            previous_truth = None
        if previous_truth is not None and actual <= previous_truth:
            raise ValueError("Truth must increase strictly within each pool.")
        previous_truth = actual
        predicted = _finite_point(forecast[column])
        scaled_errors.append(abs(actual - predicted) / (high - low))
    return math.fsum(scaled_errors) / len(scaled_errors)
