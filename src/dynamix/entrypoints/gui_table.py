"""Format Tk forecast table rows without requiring a window system."""

from collections.abc import Mapping, Sequence

from dynamix.domain import round_clamp_ball


def forecast_row(model: str, predictions: Mapping[str, object], columns: Sequence[str]) -> list:
    row = [model]
    for ts in columns:
        ball = round_clamp_ball(ts, predictions.get(ts))
        row.append("-" if ball is None else ball)
    return row
