"""Pure preparations for the Insights page and single-file run report."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go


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
BUILDERS: tuple[tuple[str, Builder], ...] = ()


def prepare(evidence: Mapping) -> list[Section | Unavailable]:
    sections = []
    for title, build in BUILDERS:
        try:
            sections.extend(build(evidence))
        except (AttributeError, ValueError, KeyError, TypeError, IndexError, ArithmeticError):
            sections.append(Unavailable(title, "Saved evidence is malformed for this section."))
    return sections
