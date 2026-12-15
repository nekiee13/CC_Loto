"""Saved backtest coverage. Rows describe forecasts before portfolio selection."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd


STATUSES = ("Hit", "Near miss", "Miss", "Failed", "Skipped", "Absent", "Incomplete")
COLORS = ("#0072b2", "#e69f00", "#a9b5c3", "#d55e00", "#6b563b", "#f0f0f0", "#252525")


def parsed_digest(frame):
    """Hash ordered timestamps and seven integer positions, independent of CSV formatting."""
    digest = hashlib.sha256()
    digest.update(frame.index.to_numpy(dtype="datetime64[ns]").astype("<i8").tobytes())
    digest.update(frame.to_numpy(dtype="<i8").tobytes())
    return digest.hexdigest()


def training_segment(frame, segments, start):
    raw = frame.attrs.get("input_csv_sha256")
    relationship = "initial"
    if segments:
        previous = segments[-1]
        count = previous.get("row_count")
        if not raw or not previous.get("parsed_sha256"):
            relationship = "unknown"
        elif count > len(frame) or parsed_digest(frame.iloc[:count]) != previous["parsed_sha256"]:
            relationship = "changed history"
        elif previous.get("input_csv_sha256") == raw:
            relationship = "same file"
        else:
            relationship = "added draws" if count < len(frame) else "same parsed history"
    return dict(first_step=start, last_step=start - 1, row_count=len(frame),
                input_csv_sha256=raw, parsed_sha256=parsed_digest(frame), relationship=relationship)


def coverage_snapshot(grid, plan=None):
    """Summarize the exact expanded frame in hand, retaining explicit missing cells."""
    observed = grid[["dataset_index", "model", "ts", "rounding_id", "pred", "true", "rounded"]]
    ids = sorted(map(int, observed.dataset_index.unique()))
    models = sorted(observed.model.unique())
    positions = sorted(observed.ts.unique())
    if plan:
        ids = sorted(set(ids).union(plan["events"]))
        models = sorted(set(models).union(plan["models"]))
        positions = sorted(set(positions).union(plan["positions"]))
    columns = [(m, ts) for m in models for ts in positions]
    # Each entry represents one event/model/position. Store a compact rectangular matrix.
    states = pd.DataFrame("Absent", index=ids, columns=pd.MultiIndex.from_tuples(columns))
    if plan:
        for model in plan["skipped_models"]:
            states.loc[:, model] = "Skipped"
        for event, model, ts in plan["failures"]:
            if event in states.index and (model, ts) in states.columns:
                states.at[event, (model, ts)] = "Failed"
    keys = ["dataset_index", "model", "ts"]
    unique = observed.drop_duplicates()
    matches = unique.rounded.eq(unique.true)
    stats = unique.assign(half=unique.rounding_id.eq(2), hit=matches,
                          half_hit=unique.rounding_id.eq(2) & matches,
                          valid_id=unique.rounding_id.between(1, 7)).groupby(keys).agg(
        rules=("rounding_id", "nunique"), rows=("rounding_id", "size"), pred=("pred", "nunique"),
        valid=("valid_id", "all"), half=("half", "any"), hit=("hit", "any"),
        half_hit=("half_hit", "any"))
    truths = unique.groupby(["dataset_index", "ts"]).true.nunique()
    for (event, model, ts), row in zip(stats.index, stats.itertuples(index=False)):
        status = "Incomplete"
        if (row.valid and row.rules == row.rows and row.pred == 1 and row.half
                and truths.at[(event, ts)] == 1):
            if row.half_hit:
                status = "Hit"
            elif row.hit:
                status = "Near miss"
            elif row.rules == 7:
                status = "Miss"
        states.at[event, (model, ts)] = status
    return dict(version=1, planned=bool(plan), events=ids, columns=columns,
                codes=["".join(str(STATUSES.index(s)) for s in row)
                       for row in states.itertuples(index=False, name=None)])


def load_plan(directory: Path):
    try:
        plan = json.loads((directory / "coverage.json").read_bytes())
        if plan["version"] != 1 or not re.fullmatch("[0-9a-f]{64}", plan["input_csv_sha256"]):
            return None
        models, positions, events = (set(plan[key]) for key in ("models", "positions", "events"))
        if (not models or not positions or not events or not all(type(i) is int for i in events)
                or not all(isinstance(s, str) and s for s in models | positions)
                or not set(plan["skipped_models"]) <= models
                or any(i not in events or m not in models or s not in positions
                       for i, m, s in plan["failures"])):
            return None
        segments = plan["training_segments"]
        if (not isinstance(segments, list) or not all(isinstance(s, dict) for s in segments)
                or segments[-1]["input_csv_sha256"] != plan["input_csv_sha256"]):
            return None
        return plan
    except (OSError, ValueError, TypeError, KeyError, IndexError):
        pass
    return None


def summary_evidence(grid, fingerprint, membership, plan=None, rolling=False):
    evidence = {}
    if plan:
        evidence.update(input_csv_sha256=plan["input_csv_sha256"],
                        training_segments=plan["training_segments"])
    if "permutation_arm" in fingerprint:
        evidence["coverage_unavailable"] = "Permutation experiment arm. Outcomes may be reassigned."
    else:
        if rolling:
            ids = set(membership["train_steps_dataset_index"] + membership["eval_steps_dataset_index"])
            grid = grid[grid.dataset_index.isin(ids)]
            if plan:
                plan = dict(plan, events=sorted(ids.intersection(plan["events"])))
        evidence.update(grid_evidence(grid, plan))
    return evidence


def grid_evidence(grid, plan=None):
    from dynamix.rounding_comparison import snapshot
    coverage = coverage_snapshot(grid, plan)
    return {"backtest_coverage": coverage, "rounding_comparison": snapshot(grid, coverage)}
