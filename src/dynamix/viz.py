"""Pure preparations for the Insights page and single-file run report."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go
from dynamix.coverage_map import COLORS, STATUSES


@dataclass
class Section:
    title: str
    evidence: str
    frame: pd.DataFrame
    figure: go.Figure

    def display_table(self):
        """Use identical, round-trippable numeric text on both surfaces."""
        return self.frame.apply(lambda column: column.map(
            lambda value: "—" if pd.isna(value) else str(value)
        ))


@dataclass
class Unavailable:
    title: str
    reason: str


# Each preparation returns its value table and a figure built from that table.
Builder = Callable[[Mapping], list[Section | Unavailable]]
def backtest_coverage(evidence):
    title = "Did the run work?"
    summary = evidence["summary"]
    data = summary.get("backtest_coverage")
    if not data:
        return [Unavailable(title, summary.get("coverage_unavailable",
                            "Coverage unavailable. This summary has no saved coverage map."))]
    columns = [f"{model} · {position}" for model, position in data["columns"]]
    events = data["events"]
    if (data["version"] != 1 or len(data["codes"]) != len(events) or
            any(len(row) != len(columns) for row in data["codes"])):
        raise ValueError("Invalid coverage dimensions")
    labels = [[STATUSES[int(code)] for code in row] for row in data["codes"]]
    frame = pd.DataFrame(labels, columns=columns, index=events)
    values = frame.apply(lambda column: column.map(STATUSES.index)).T
    n = len(STATUSES)
    scale = [(offset / n, color) for i, color in enumerate(COLORS) for offset in (i, i + 1)]
    figure = go.Figure(go.Heatmap(
        x=events, y=columns, z=values.to_numpy().tolist(), text=frame.T.to_numpy().tolist(),
        hovertemplate="Event %{x}<br>%{y}<br>%{text}<extra></extra>",
        zmin=-0.5, zmax=n - 0.5, colorscale=scale,
        colorbar=dict(tickvals=list(range(n)), ticktext=STATUSES)))
    figure.update_layout(xaxis_title="Backtest event", xaxis_type="category",
                         yaxis=dict(autorange="reversed"), height=max(360, 20 * len(columns)))
    scope = "Saved selection and event plan." if data["planned"] else "Partial scope: observed models, positions and event IDs only."
    note = (f"{frame.size:,} cells. {scope} Hit uses half-up rounding. Near miss means another "
            "saved rounding alone matched. Miss requires all seven rules. Failed needs a recorded "
            "cell error. Skipped means a selected model was disabled. Absent means no result or "
            "recorded reason. Incomplete means the available rows cannot classify the forecast.")
    return [Section(title, note, frame.rename_axis("Event").reset_index(), figure)]


BUILDERS: tuple[tuple[str, Builder], ...] = (("Did the run work?", backtest_coverage),)


def prepare(evidence: Mapping) -> list[Section | Unavailable]:
    sections = []
    for title, build in BUILDERS:
        try:
            sections.extend(build(evidence))
        except (AttributeError, ValueError, KeyError, TypeError, IndexError, ArithmeticError):
            sections.append(Unavailable(title, "Saved evidence is malformed for this section."))
    return sections
