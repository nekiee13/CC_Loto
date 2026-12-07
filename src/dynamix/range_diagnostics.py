"""Cumulative display-range excursions in original finite stat predictions."""

import math

from dynamix.domain import TS_VALUE_DOMAINS


WARNING_PREFIX = "Prediction range warning: "


def new_range_summary(models, series, first_index):
    return {
        "first_measured_index": first_index,
        "by_model": {
            model: {ts: {"outside": 0, "finite": 0, "rate": None} for ts in series}
            for model in models
        },
    }


def observe_step(summary, forecasts):
    """Return updated counts for one original step. Preserve the checkpoint on failure."""
    updated = {}
    for model, previous in summary["by_model"].items():
        cells = previous.copy()
        for ts, value in forecasts.get(model, {}).items():
            if not math.isfinite(value):
                continue
            low, high = TS_VALUE_DOMAINS[ts]
            count = cells[ts]["finite"] + 1
            outside = cells[ts]["outside"] + int(value < low or value > high)
            cells[ts] = {"outside": outside, "finite": count, "rate": outside / count}
        updated[model] = cells
    return {**summary, "by_model": updated}


def range_report_lines(summary, threshold):
    """Render the measured coverage and counts for the persisted stat report."""
    if not summary:
        yield "Raw prediction ranges: unavailable for this checkpoint."
        return
    yield f"Raw prediction ranges from dataset index {summary['first_measured_index']} (earlier coverage unavailable):"
    for model, cells in summary["by_model"].items():
        for ts, cell in cells.items():
            rate = cell["rate"]
            percentage = "no finite observations" if rate is None else f"{rate:.2%}"
            yield f"{model} {ts}: {cell['outside']}/{cell['finite']} outside ({percentage})"
            if rate is not None and rate > threshold:
                yield f"{WARNING_PREFIX}{model} {ts} exceeds {threshold:.2%} ({percentage})."
