"""Draw-level uncertainty for realized strategy performance on EVAL."""
from collections.abc import Mapping, Sequence
from numbers import Integral
from math import isfinite

import numpy as np


def classify_edge(low, high, *, draws, exposure, ece, sample_status, max_width_per_draw=1.0,
                  max_ece=0.10) -> tuple[str, str]:
    """Classify unrounded total-EUR bounds and strategy probability calibration."""
    if exposure != "matched":
        return "UNCERTAIN", "Exposure differs or is unknown"
    if sample_status != "valid":
        return "UNCERTAIN", "Invalid draw observations"
    if draws < 2 or low is None or high is None or not all(map(isfinite, (low, high))) or low > high:
        return "UNCERTAIN", "Insufficient draw or interval evidence"
    if low <= 0:
        return "NO_EDGE", "Interval includes a nonpositive edge"
    if draws < 10 or low == high:
        return "UNCERTAIN", "Positive evidence requires ten draws and nonzero interval width"
    if high - low > max_width_per_draw * draws:
        return "UNCERTAIN", "Interval exceeds the width limit"
    if ece is None or not isfinite(ece) or not 0 <= ece <= 1:
        return "UNCERTAIN", "Calibration unavailable"
    if ece > max_ece:
        return "WEAK_EDGE", "Calibration error exceeds the limit"
    return "ROBUST_EDGE", "Positive interval within width and calibration limits"


def bootstrap_intervals(
    rows: Sequence[Mapping], *, seed: int, control_rows: Sequence[Mapping] = (),
    resamples: int = 2000,
) -> dict[str, float | None]:
    """Resample complete portfolios for one strategy, paired with the control by dataset index.

    Return linear 2.5/97.5 percentiles expanded to contain the observation.
    Empty samples have no estimates. Malformed or repeated draws raise ValueError.
    A single draw has no empirical variation and yields coincident endpoints.
    """
    if isinstance(resamples, bool) or not isinstance(resamples, Integral) or resamples < 1:
        raise ValueError("resamples must be a positive integer")
    result = {f"{metric}_ci_{side}": None for metric in ("net_eur", "edge_eur", "realized_rate")
              for side in ("low", "high")}
    if not rows:
        return result
    try:
        ids = [row["dataset_index"] for row in rows]
        strategies = {row["optimizer"] for row in rows}
        profits = np.asarray([row["profit"] for row in rows], dtype=float)
        successes = np.asarray([row["success_ge_H"] for row in rows], dtype=float)
    except (TypeError, KeyError, ValueError) as exc:
        raise ValueError("incomplete strategy observations") from exc
    if (len(strategies) != 1 or None in strategies or
            any(isinstance(i, bool) or not isinstance(i, Integral) for i in ids) or
            len(set(ids)) != len(rows)):
        raise ValueError("expected unique dataset indices for a single strategy")
    if (profits.shape != (len(rows),) or successes.shape != profits.shape or
            not np.isfinite(profits).all() or not np.isin(successes, (0, 1)).all()):
        raise ValueError("expected finite portfolio profits and binary draw successes")
    paired = None
    if control_rows:
        try:
            by_id = {row["dataset_index"]: float(row["profit"]) for row in control_rows}
            if (len(by_id) == len(control_rows) and by_id.keys() == set(ids)
                    and all(isinstance(i, Integral) and not isinstance(i, bool) for i in by_id)
                    and all(map(isfinite, by_id.values()))):
                paired = profits - np.asarray([by_id[i] for i in ids])
        except (KeyError, TypeError, ValueError):
            pass  # The strategy-only metrics are still available.
    rng = np.random.default_rng(seed)
    nets = np.empty(resamples)
    rates = np.empty(resamples)
    edges = np.empty(resamples) if paired is not None else None
    # Bound temporary draw-index storage for long evaluation histories.
    batch = max(1, 100000 // len(rows))
    for start in range(0, resamples, batch):
        stop = min(start + batch, resamples)
        indices = rng.integers(len(rows), size=(stop - start, len(rows)))
        nets[start:stop] = profits[indices].sum(axis=1)
        if paired is not None:
            edges[start:stop] = paired[indices].sum(axis=1)
        rates[start:stop] = successes[indices].mean(axis=1)
    for name, samples, point in (("net_eur", nets, profits.sum()),
                                 ("realized_rate", rates, successes.mean())):
        low, high = np.quantile(samples, (0.025, 0.975), method="linear")
        result[f"{name}_ci_low"] = float(min(point, low))
        result[f"{name}_ci_high"] = float(max(point, high))
    if paired is not None:
        low, high = np.quantile(edges, (0.025, 0.975), method="linear")
        result["edge_eur_ci_low"] = float(min(paired.sum(), low))
        result["edge_eur_ci_high"] = float(max(paired.sum(), high))
    return result
