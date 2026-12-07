"""Inclusive output bounds and display rounding for model predictions.

Decimal numeric strings (including underscores) follow the same rules as
numbers. Missing, unsupported and out-of-float-range inputs return None.
Unknown series round without clamping. Historical draws are validated in
lottery_rules. Standalone opt.OptConfig carries configurable display defaults.
"""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from math import isfinite


TS_VALUE_DOMAINS = {f"TS_{i}": (1, 50 if i <= 5 else 12) for i in range(1, 8)}


def _number(value: object) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return number if number.is_finite() and isfinite(float(number)) else None


def clamp(ts: str, value: object) -> Decimal | None:
    """Limit a finite value to its display range without rounding it."""
    number = _number(value)
    bounds = TS_VALUE_DOMAINS.get(ts)
    if number is None or bounds is None:
        return number
    low, high = bounds
    return max(Decimal(low), min(number, Decimal(high)))


def round_half_up(value: object) -> int | None:
    """Round to nearest integer, with exact ties away from zero."""
    number = _number(value)
    if number is None:
        return None
    return int(number.to_integral_value(rounding=ROUND_HALF_UP))


def round_clamp_ball(ts: str, value: object) -> int | None:
    """Return a display ball, or None for a missing prediction."""
    return round_half_up(clamp(ts, value))
