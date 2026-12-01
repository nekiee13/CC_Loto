"""Validated domains for the ordered lottery truth columns."""

from __future__ import annotations

import math
from typing import Any


TRUTH_BOUNDS: dict[str, tuple[int, int]] = {
    "TS_1": (1, 46),
    "TS_2": (2, 47),
    "TS_3": (3, 48),
    "TS_4": (4, 49),
    "TS_5": (5, 50),
    "TS_6": (1, 11),
    "TS_7": (2, 12),
}


def validate_truth_value(value: Any, ts: str, *, context: str = "truth") -> int:
    """Return an integer truth or report the first invalid value and its location."""
    bounds = TRUTH_BOUNDS.get(str(ts))
    if bounds is None:
        raise ValueError(f"Invalid truth at {context}: unknown TS column {ts!r}")
    low, high = bounds
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError):
        numeric = math.nan
    if not math.isfinite(numeric) or numeric != math.trunc(numeric) or not low <= numeric <= high:
        raise ValueError(
            f"Invalid truth at {context}, column '{ts}', value={value!r}; "
            f"expected integer {low}..{high}"
        )
    return int(numeric)
