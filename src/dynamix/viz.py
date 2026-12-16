"""Pure preparations for the Insights page and single-file run report."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from math import ceil, isclose, isfinite, sqrt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dynamix.coverage_map import COLORS, STATUSES
from dynamix.naive_core import ANALYTIC_MODELS, LEGACY_MODELS, NAIVE_MODELS

DEFAULT_WINDOW = 50
ALL_POSITIONS = "All positions"
POSITIONS = tuple(f"TS_{i}" for i in range(1, 8))
EQUITY_GUIDE = ("https://github.com/nekiee13/CC_Loto/blob/main/docs/visualization_guide.md"
                "#3-equity-and-the-pointwise-random-band")


@dataclass
class Section:
    title: str
    evidence: str
    frame: pd.DataFrame
    figure: go.Figure
    guide: str | None = None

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


def _coverage_codes(data):
    events = data["events"]
    pairs = data["columns"]
    if (data["version"] != 1 or type(data["planned"]) is not bool or not events or
            any(type(i) is not int for i in events) or events != sorted(set(events)) or not pairs or
            any(not isinstance(pair, (list, tuple)) or len(pair) != 2 or
                not all(isinstance(s, str) and s for s in pair) for pair in pairs) or
            len(data["codes"]) != len(events) or
            any(not isinstance(row, str) or len(row) != len(pairs) or
                set(row) - set("0123456") for row in data["codes"])):
        raise ValueError("Invalid coverage matrix")
    columns = pd.MultiIndex.from_tuples([tuple(pair) for pair in pairs], names=["Model", "Position"])
    if not columns.is_unique:
        raise ValueError("Duplicate model/position in coverage")
    return pd.DataFrame([list(row) for row in data["codes"]], index=events, columns=columns)


def backtest_coverage(evidence):
    title = "Did the run work?"
    summary = evidence["summary"]
    data = summary.get("backtest_coverage")
    if not data:
        return [Unavailable(title, summary.get("coverage_unavailable",
                            "Coverage unavailable. This summary has no saved coverage map."))]
    codes = _coverage_codes(data)
    columns = [f"{model} · {position}" for model, position in codes.columns]
    codes.columns = columns
    frame = codes.apply(lambda column: column.map(dict(zip("0123456", STATUSES))))
    values = codes.astype(int).T
    n = len(STATUSES)
    scale = [(offset / n, color) for i, color in enumerate(COLORS) for offset in (i, i + 1)]
    figure = go.Figure(go.Heatmap(
        x=codes.index.tolist(), y=columns, z=values.to_numpy().tolist(), text=frame.T.to_numpy().tolist(),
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


def model_family(model):
    if model in NAIVE_MODELS:
        return "Naive"
    if model in ANALYTIC_MODELS:
        return "Analytic"
    if model in ("DynaMix", "PCE"):
        return model
    return "Darts" if model in LEGACY_MODELS else "Other models"


def hits_over_time(evidence):
    summary = evidence["summary"]
    title = "Hits over time"
    data = summary.get("backtest_coverage")
    if (summary.get("coverage_unavailable") or "permutation_arm" in (summary.get("grid_fingerprint") or {})
            or not data):
        return [Unavailable(title, summary.get("coverage_unavailable") or
                            "Timeline unavailable for this source. Choose an ordinary saved grid or summary with coverage.")]
    events = data["events"]
    cells = _coverage_codes(data)
    window = evidence.get("window", DEFAULT_WINDOW)
    position = evidence.get("position", ALL_POSITIONS)
    if position != ALL_POSITIONS:
        if position not in cells.columns.get_level_values("Position"):
            return [Unavailable(title, f"No saved observations for position {position}.")]
        cells = cells.loc[:, pd.IndexSlice[:, position]]
    mode = "planned" if data["planned"] else "recorded"
    scope = " Fold membership only." if summary.get("cross_fold_status") == "fold_component" else ""
    note = (f"Last {window} {mode} events, including the displayed event. {position}.{scope} "
            "Each eligible model/position observation counts once. Hit uses half-up rounding; "
            "near miss means half-up missed and another saved rounding matched. "
            "A gap means zero eligible observations. Rates can move by chance or with the mix of "
            "eligible positions. No chance rate is shown here. A higher line does not justify choosing "
            "a model or rounding.")
    totals = []
    for model in cells.columns.get_level_values("Model").unique():
        group = cells[model]
        counts = pd.DataFrame({"Hits": group.eq("0").sum(axis=1),
                               "Near misses": group.eq("1").sum(axis=1),
                               "Eligible": group.isin(["0", "1", "2"]).sum(axis=1)})
        counts = counts.rolling(min(window, len(events)), min_periods=1).sum().astype(int)
        counts.insert(0, "Events in window", [min(i + 1, window) for i in range(len(events))])
        counts.insert(0, "Model", model)
        counts.insert(0, "Event", events)
        counts["Window"] = counts["Events in window"].map(lambda n: "Partial" if n < window else "Full")
        counts["Family"] = model_family(model)
        totals.append(counts)
    panels = []
    for family, frame in pd.concat(totals, ignore_index=True).groupby("Family", sort=True):
        for numerator, measure in [("Hits", "Hit rate"), ("Near misses", "Near-miss rate")]:
            table = frame[["Event", "Family", "Model", "Events in window", "Window", numerator, "Eligible"]].copy()
            table[measure] = table[numerator].div(table["Eligible"].where(table["Eligible"] > 0))
            figure = go.Figure()
            for model, series in table.groupby("Model", sort=False):
                figure.add_scatter(name=model, x=series.Event.tolist(),
                                   y=[None if pd.isna(v) else v for v in series[measure]],
                                   mode="lines+markers", connectgaps=False)
            figure.update_layout(xaxis_title="Backtest event", yaxis_title=measure,
                                 yaxis_range=[0, 1], yaxis_tickformat=".0%")
            panels.append(Section(f"{title} · {family} · {measure}", note, table, figure))
    return panels


def comparing_roundings(evidence):
    from dynamix.rounding_comparison import ALL_ERAS, comparison_frame
    title = "Comparing the roundings"
    summary = evidence["summary"]
    if summary.get("coverage_unavailable") or "permutation_arm" in (summary.get("grid_fingerprint") or {}):
        return [Unavailable(title, summary.get("coverage_unavailable") or "Permutation experiment arm.")]
    if "rounding_comparison" not in summary:
        return [Unavailable(title, "No saved per-rule comparison. Select a saved StatGrid to calculate one.")]
    era = evidence.get("era", ALL_ERAS)
    position = evidence.get("position", ALL_POSITIONS)
    frame = comparison_frame(summary["rounding_comparison"], position, era, evidence.get("verified_star_dates", False))
    if frame.empty:
        return [Unavailable(title, "No saved rounding observations for this position and date filter.")]
    note = (f"{position} · {era}. Each eligible cell has one consistent truth and forecast and all seven rules. "
            "Omitted cells lack complete, consistent evidence. Rules grouped on one row gave identical balls "
            "on every eligible cell. Expected hits add the position-specific chance of each saved ball. "
            "Star chance needs confirmed dates and a known era. Select one position for the hit count SD "
            "under independent draws. The paired counts compare each rule with half-up on differing balls. "
            "Choosing a rule requires a TRAIN decision, later EVAL draws and the comparison count.")
    sections = []
    for model, table in frame.groupby("Model", sort=True):
        fig = go.Figure()
        for column in ("Hits", "Expected hits", "Rule alone hit", "Half-up alone hit"):
            values = [None if pd.isna(n) else n for n in table[column]]
            fig.add_bar(name=column, x=table.Rules.tolist(), y=values)
        fig.update_layout(barmode="group", xaxis_title="Saved rounding rules", yaxis_title="Hits")
        sections.append(Section(f"{title} · {model}", note, table, fig))
    return sections


def position_distributions(evidence):
    """Prepare positional frequencies and exact fair-draw odds from one CSV snapshot."""
    from dynamix.order_stats import pmf

    sections = []
    unavailable = set()
    for row in evidence["positions"]:
        era = row["era"]
        if row["observed"] is None:
            if era not in unavailable:
                sections.append(Unavailable(f"Stars · {era}", row["conclusion"]))
                unavailable.add(era)
            continue
        position = row["target"]
        index = int(position.split("_")[1])
        population = len(row["observed"])
        probs = pmf(index if era == "all" else index - 5, population, 5 if era == "all" else 2)
        draws = row["draws"]
        counts = row["observed"]
        frame = pd.DataFrame({"Ball": range(1, population + 1), "Count": counts,
                              "Observed share": [count / draws for count in counts], "Exact probability": probs})
        frame["Share difference"] = frame["Observed share"] - frame["Exact probability"]
        frame["Expected count"] = draws * probs
        frame["Single-cell count SD"] = (draws * probs * (1 - probs)) ** 0.5
        fig = go.Figure()
        fig.add_bar(name="Observed share", x=frame.Ball.tolist(), y=frame["Observed share"].tolist(),
                    customdata=frame[["Count", "Share difference"]].values.tolist(),
                    hovertemplate="Ball %{x}<br>Share %{y:.2%}<br>Count %{customdata[0]:.0f}"
                                  "<br>Gap %{customdata[1]:+.2%}<extra></extra>")
        fig.add_scatter(name="Exact probability", x=frame.Ball.tolist(), y=frame["Exact probability"].tolist(),
                        mode="lines+markers",
                        customdata=frame[["Expected count", "Single-cell count SD"]].values.tolist(),
                        hovertemplate="Ball %{x}<br>Probability %{y:.2%}<br>Expected count %{customdata[0]:.2f}"
                                      "<br>Single-cell count SD %{customdata[1]:.2f}<extra></extra>")
        fig.update_layout(xaxis_title="Ball", yaxis_title="Share of draws", yaxis_tickformat=".0%")
        pool = "5/50" if era == "all" else era
        dates = {"all": "all draw dates", "2/10": "10 October 2014 through 24 March 2022",
                 "2/12": "from 25 March 2022"}[era]
        note = (f"{draws} draws · {pool} · {dates}. The line shows the exact fair-draw odds for this sorted position. "
                "The count SD describes one ball's count under independent draws. When examining many "
                "balls and positions, some gaps will occur by chance. See Draw fairness for the "
                "tests and their multiple-comparison adjustment.")
        sections.append(Section(f"{position} · {pool}", note, frame, fig))
    return sections


def _saved_values(values, events):
    if len(values) != len(events) or not all(type(v) in (float, int) and isfinite(v) for v in values):
        raise ValueError("Invalid saved equity values")
    return values


def _equity_frame(saved, summary, strategy, events):
    values = saved["strategies"][strategy]
    metrics = summary["scoreboard"][strategy]
    if values.get("reason"):
        raise ValueError(values["reason"])
    frame = pd.DataFrame({"Event": events, "Net EUR": _saved_values(values["net"], events),
                          "Cumulative ticket cost EUR": _saved_values(values["cost"], events)})
    frame["Cumulative net EUR"] = frame["Net EUR"].cumsum()
    if (metrics["sample_status"] != "valid" or
            not isclose(frame["Cumulative net EUR"].iloc[-1], metrics["net_eur"], rel_tol=1e-12, abs_tol=1e-9)):
        raise ValueError("Saved equity does not match the strategy scoreboard.")
    band = saved["band"]
    distribution = summary.get("baseline_distribution") or {}
    note = "Random band unavailable for the saved EVAL observations."
    if metrics["exposure"] != "matched":
        note = "Random band unavailable because ticket exposure differs or is unknown."
    elif band:
        lower = _saved_values(band["p5"], events)
        upper = _saved_values(band["p95"], events)
        seeds = band["seeds"]
        if (band["events"] == events and band["first_seed"] == 0
                and type(seeds) is int and seeds > 0 and seeds == distribution.get("n_seeds")
                and band["tickets_per_draw"] == metrics["control_tickets_per_draw"]
                and all(a <= b for a, b in zip(lower, upper))
                and isclose(lower[-1], distribution["p5"], rel_tol=1e-12, abs_tol=1e-9)
                and isclose(upper[-1], distribution["p95"], rel_tol=1e-12, abs_tol=1e-9)):
            frame["Random p5 EUR"] = lower
            frame["Random p95 EUR"] = upper
            frame["Random seeds"] = seeds
            if seeds == 1:
                note = "Random band: both boundaries follow the single seed's path."
            else:
                note = (f"Random band: 5th to 95th percentile across {seeds} seeds. "
                        "Each percentile is computed at one draw. Small seed counts give a coarse reference.")
    reference = summary["scoreboard"].get("analytic_reference", {})
    if (metrics.get("analytic_comparison") in ("higher", "tied", "lower") and reference.get("status") == "measured"
            and reference.get("exposure") == "matched" and reference.get("eval_draw_ids") == events):
        draws = reference["draws"]
        if [row["dataset_index"] for row in draws] == events:
            path = pd.Series(_saved_values([row["net_eur"] for row in draws], events)).cumsum()
            if isclose(path.iloc[-1], reference["net_eur"], rel_tol=1e-12, abs_tol=1e-9):
                frame["Rule-only cumulative net EUR"] = path
    return frame, note


def equity_curves(evidence):
    title = "Money over time"
    summary = evidence["summary"]
    if "permutation_arm" in (summary.get("grid_fingerprint") or {}):
        return [Unavailable(title, "Permutation experiment arm.")]
    if summary.get("coverage_unavailable"):
        return [Unavailable(title, summary["coverage_unavailable"])]
    saved = summary.get("equity")
    if not saved:
        return [Unavailable(title, "No saved EVAL equity paths. Final seed totals cannot recover the random band.")]
    events = saved["events"]
    if (saved["version"] != 1 or not events or any(type(event) is not int for event in events)
            or len(set(events)) != len(events) or events != summary["slice"]["eval_steps_dataset_index"]):
        return [Unavailable(title, "Saved equity does not match the EVAL draw IDs.")]
    sections = []
    for strategy in sorted(summary["scoreboard"].keys() - {"naive_greedy", "analytic_reference"}):
        name = f"{title} · {strategy}"
        try:
            frame, note = _equity_frame(saved, summary, strategy, events)
        except (ValueError, KeyError, TypeError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "Missing or malformed saved EVAL observations."
            sections.append(Unavailable(name, reason))
            continue
        fig = go.Figure()
        if "Random seeds" in frame:
            fig.add_scatter(x=events, y=frame["Random p5 EUR"].tolist(), name="Random p5", mode="lines",
                            line={"width": 1, "color": "#89b2cd"})
            fig.add_scatter(x=events, y=frame["Random p95 EUR"].tolist(), name="Random p95", mode="lines",
                            fill="tonexty", fillcolor="rgba(137,178,205,0.28)",
                            line={"width": 1, "color": "#89b2cd"})
        fig.add_scatter(x=events, y=frame["Cumulative net EUR"].tolist(), name=strategy, mode="lines+markers",
                        customdata=frame["Cumulative ticket cost EUR"].tolist(),
                        hovertemplate="Event %{x}<br>Net EUR %{y:.2f}<br>Ticket cost EUR %{customdata:.2f}")
        if "Rule-only cumulative net EUR" in frame:
            fig.add_scatter(x=events, y=frame["Rule-only cumulative net EUR"].tolist(),
                            name="Rule-only reference", mode="lines+markers")
        fig.add_hline(y=0, line_dash="dot", line_color="#667387")
        fig.update_layout(xaxis_title="EVAL event", yaxis_title="Cumulative net EUR")
        scope = " Fold EVAL only." if summary.get("cross_fold_status") == "fold_component" else ""
        sections.append(Section(name, note + scope + " The zero line marks break-even. "
                                "Band crossings are descriptive and have no sequential significance level.",
                                frame, fig, guide=EQUITY_GUIDE))
    return sections or [Unavailable(title, "No saved strategy equity paths.")]


def permutation_histograms(evidence):
    title = "Luck check"
    control = evidence.get("permutation")
    if control is None:
        return [Unavailable(title, "Choose an ordinary saved optimizer summary for the matching permutation control.")]
    if not control.rows:
        return [Unavailable(title, control.status)]
    sections = []
    ordinary = {name for name, row in evidence["summary"]["scoreboard"].items()
                if row.get("role") != "descriptive_control"}
    for strategy in sorted(ordinary & control.rows.keys()):
        row = control.rows[strategy]
        name = f"{title} · {strategy}"
        edges = [trial["edge_eur"] for trial in row["shuffled"] if trial["status"] == "valid"]
        planned = row["planned"]
        p = row["permutation_p"] if row["status"] == "complete" else None
        result = f"Permutation p = {p}" if p is not None else "Permutation p unavailable"
        count_note = (f"{len(edges)} of {planned} shuffles valid. "
                      f"{row['failed']} failed, {row['unavailable']} unavailable. {result}.")
        reasons = sorted({trial["reason"] for trial in [row["observed"], *row["shuffled"]]
                          if trial["status"] != "valid" and trial.get("reason")})
        if reasons:
            count_note += " Recorded reasons: " + ", ".join(reasons) + "."
        if not edges:
            sections.append(Unavailable(name, count_note + " No valid shuffled edges to plot."))
            continue
        if min(edges) == max(edges):
            limits = [edges[0], edges[0]]
            counts = [len(edges)]
        else:
            counts, limits = np.histogram(edges, bins=min(40, ceil(sqrt(len(edges)))))
        frame = pd.DataFrame({"Lower edge EUR": limits[:-1], "Upper edge EUR": limits[1:], "Shuffles": counts})
        frame["Upper edge included"] = [False] * (len(frame) - 1) + [True]
        low, high = frame["Lower edge EUR"], frame["Upper edge EUR"]
        fig = go.Figure(go.Bar(x=(low / 2 + high / 2).tolist(), y=frame["Shuffles"].tolist(),
                               width=(high - low).tolist() if min(edges) != max(edges) else None,
                               customdata=frame[["Lower edge EUR", "Upper edge EUR", "Upper edge included"]].values.tolist(),
                               hovertemplate="Lower edge %{customdata[0]} EUR<br>Upper edge %{customdata[1]} EUR"
                                             "<br>Upper edge included %{customdata[2]}<br>Shuffles %{y}<extra></extra>"))
        observed = row["observed_edge_eur"]
        if observed is not None:
            fig.add_vline(x=observed, line_color="#b54d36", annotation_text=f"Observed {observed} EUR · {result}")
            count_note += (f" Observed edge {observed} EUR. {row['tail_count']} shuffled edges reached or exceeded it. "
                           f"Of those, {row['tie_count']} tied.")
        note = (f"{count_note} Smallest possible p at K={planned} for a complete control is {1 / (planned + 1)}. "
                "The p-value is per strategy, with no adjustment for examining several strategies. "
                "Whole draw outcomes were shuffled within TRAIN and EVAL separately against fixed forecasts.")
        fig.update_layout(xaxis_title="Shuffled edge EUR", yaxis_title="Shuffles", bargap=0)
        sections.append(Section(name, note, frame, fig))
    return sections or [Unavailable(title, control.status)]


BUILDERS: tuple[tuple[str, Builder], ...] = (("Did the run work?", backtest_coverage),
                                             ("Hits over time", hits_over_time),
                                             ("Comparing the roundings", comparing_roundings),
                                             ("Money over time", equity_curves),
                                             ("Luck check", permutation_histograms))


def prepare(evidence: Mapping) -> list[Section | Unavailable]:
    sections = []
    for title, build in BUILDERS:
        try:
            sections.extend(build(evidence))
        except (AttributeError, ValueError, KeyError, TypeError, IndexError, ArithmeticError):
            sections.append(Unavailable(title, "Saved evidence is malformed for this section."))
    return sections
