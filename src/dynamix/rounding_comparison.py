"""Paired descriptive comparisons of the seven saved rounding rules."""
from __future__ import annotations

from math import sqrt

import numpy as np
import pandas as pd

from dynamix.fairness import STAR_CHANGE
from dynamix.order_stats import pmf


ALL_ERAS = "All dates"
ERAS = ("Before change", "From change", "Unknown date")
LABELS = ("Truncate", "Half-up", "Floor", "Ceiling", "Half-even", "Half-down", "Half-away")
RULES = tuple(range(1, 8))


def _event_eras(grid):
    if "step_date" not in grid:
        return {}
    dates = grid[["dataset_index", "step_date"]].drop_duplicates().copy()
    # Stage 2 writes ISO dates or timestamps. Numeric event IDs cannot certify an era.
    raw = dates.step_date.astype("string")
    # Keep the draw's local calendar date even when a timestamp includes an offset.
    iso_day = raw.str.extract(r"^(\d{4}-\d{2}-\d{2})(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?$",
                              expand=False)
    dates["date"] = pd.to_datetime(iso_day, format="%Y-%m-%d", errors="coerce")
    groups = dates.groupby("dataset_index").date
    valid = groups.nunique(dropna=False).eq(1)
    days = groups.first().where(valid).dropna()
    return {event: ERAS[0] if day < STAR_CHANGE else ERAS[1] for event, day in days.items()}


def _eligible(grid):
    keys = ["dataset_index", "model", "ts"]
    rows = grid[[*keys, "rounding_id", "pred", "true", "rounded"]].drop_duplicates()
    truth = rows.groupby(["dataset_index", "ts"]).true.transform("nunique").eq(1)
    finite = np.isfinite(rows[["pred", "true", "rounded"]]).all(axis=1)
    valid = truth & finite & rows.rounding_id.isin(RULES) & rows.rounded.mod(1).eq(0)
    stats = rows.assign(valid=valid).groupby(keys).agg(
        rows=("rounding_id", "size"), rules=("rounding_id", "nunique"),
        forecasts=("pred", "nunique"), valid=("valid", "all"))
    good = stats.index[(stats.rows == 7) & (stats.rules == 7) & (stats.forecasts == 1) & stats.valid]
    chosen = rows.merge(good.to_frame(index=False), on=keys)
    balls = chosen.pivot(index=keys, columns="rounding_id", values="rounded").reindex(columns=RULES)
    balls["truth"] = chosen.groupby(keys).true.first()
    return balls


def _reference(position, era):
    if position in ("TS_6", "TS_7"):
        if era == ERAS[2]:
            return None
        return pmf(int(position[-1]) - 5, 10 if era == ERAS[0] else 12, 2)
    if position in tuple(f"TS_{i}" for i in range(1, 6)):
        return pmf(int(position[-1]), 50, 5)
    return None


def _summarize(cells, position, era):
    balls = cells[list(RULES)].to_numpy()
    truth = cells.truth.to_numpy()[:, None]
    half = balls[:, [1]]
    different = balls != half
    hits = balls == truth
    reference = _reference(position, era)
    probabilities = None
    if reference is not None:
        probabilities = np.zeros(balls.shape)
        legal = (balls >= 1) & (balls <= len(reference))
        probabilities[legal] = reference[balls[legal].astype(int) - 1]
    rules = []
    for col in range(7):
        diff = different[:, col]
        same = next(i + 1 for i in range(col + 1) if np.array_equal(balls[:, i], balls[:, col]))
        row = dict(equivalent=same, hits=int(hits[:, col].sum()), differing=int(diff.sum()),
                   rule_only=int((diff & hits[:, col]).sum()), half_only=int((diff & hits[:, 1]).sum()))
        if probabilities is not None:
            p = probabilities[:, col]
            row.update(expected=float(p.sum()), variance=float(np.sum(p * (1 - p))),
                       expected_rule_only=float(p[diff].sum()), expected_half_only=float(probabilities[diff, 1].sum()))
        rules.append(row)
    return rules


def snapshot(grid, coverage):
    """Keep counts per model, position and era, including the omitted cells."""
    eras = _event_eras(grid)
    valid = _eligible(grid).reset_index()
    valid["era"] = valid.dataset_index.map(eras).fillna(ERAS[2])
    groups = {key: cells for key, cells in valid.groupby(["model", "ts", "era"])}
    era_counts = pd.Series([eras.get(event, ERAS[2]) for event in coverage["events"]]).value_counts()
    records = []
    for model, position in coverage["columns"]:
        for era, count in sorted(era_counts.items()):
            cells = groups.get((model, position, era), valid.iloc[:0])
            records.append(dict(model=model, position=position, era=era, eligible=len(cells),
                                omitted=int(count) - len(cells), rules=_summarize(cells, position, era)))
    return dict(version=1, strata=records)


def comparison_frame(data, position, era, verified):
    if data["version"] != 1:
        raise ValueError("Unknown rounding evidence version")
    selected = [s for s in data["strata"] if (position == "All positions" or s["position"] == position)
                and (era == ALL_ERAS or s["era"] == era)]
    rows = []
    for model in sorted({s["model"] for s in selected}):
        strata = [s for s in selected if s["model"] == model]
        eligible = sum(s["eligible"] for s in strata)
        omitted = sum(s["omitted"] for s in strata)
        active = [s for s in strata if s["eligible"]]
        # Equivalence over a union is the intersection of its per-stratum partitions.
        sets = {}
        for i in range(7):
            signature = tuple(s["rules"][i]["equivalent"] for s in active) if active else (i,)
            sets.setdefault(signature, []).append(i)
        for ids in sets.values():
            idx = ids[0]
            counts = [s["rules"][idx] for s in active]
            def total(key):
                return sum(row[key] for row in counts)

            def available(s):
                return ("expected" in s["rules"][idx] and
                        (s["position"] not in ("TS_6", "TS_7") or verified))

            chance = eligible > 0 and all(available(s) for s in active)
            rule_name = ", ".join(f"{i + 1} {LABELS[i]}" for i in ids)
            rows.append({"Model": model, "Rules": rule_name, "Eligible": eligible, "Omitted": omitted,
                         "Hits": total("hits"), "Hit rate": total("hits") / eligible if eligible else None,
                         "Expected hits": total("expected") if chance else None,
                         "Expected rate": total("expected") / eligible if chance else None,
                         "Hit count SD": sqrt(total("variance")) if chance and position != "All positions" else None,
                         "Different balls": total("differing"), "Rule alone hit": total("rule_only"),
                         "Half-up alone hit": total("half_only"),
                         "Expected rule alone": total("expected_rule_only") if chance else None,
                         "Expected half-up alone": total("expected_half_only") if chance else None})
    return pd.DataFrame(rows)
