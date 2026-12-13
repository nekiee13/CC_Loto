"""Fold-level reporting for the Stage 3 rolling evaluation."""
from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import mean, median, pstdev

import pandas as pd

from .opt_config import COMPARATOR_VERSION
from .opt_stability import evaluate_strategies
from .opt_seed_check import summarize_seed_check


_METRICS = (
    "net_eur", "baseline_net_eur", "edge_eur", "net_eur_ci_low", "net_eur_ci_high",
    "edge_eur_ci_low", "edge_eur_ci_high", "realized_ge_H_rate", "realized_rate_ci_low",
    "realized_rate_ci_high", "base_rate_ge_H", "baseline_rate_threshold", "baseline_percentile",
    "qany_ece", "qany_brier", "calibration_available", "sample_status", "exposure",
    "evaluated_draws", "actual_tickets", "control_tickets_per_draw", "verdict", "verdict_reason",
)


def edge_statistics(edges):
    """Descriptive statistics over the supplied fold totals, expressed in EUR."""
    functions = {"mean": mean, "median": median, "min": min, "max": max, "std": pstdev}
    return {f"{name}_edge_eur": float(function(edges)) if edges else None
            for name, function in functions.items()}


def _read_fold(root, membership, provenance, path, strategies):
    summary = json.loads(path.read_text(encoding="utf-8"))
    if summary.get("comparator_version") != COMPARATOR_VERSION:
        raise ValueError("Fold comparator version is missing or incompatible")
    draws = membership["eval_steps_dataset_index"]
    fold = dict(membership, comparator_version=COMPARATOR_VERSION, **provenance, summary_path=path.relative_to(root).as_posix(),
                control=summary["baseline"], control_distribution=summary["baseline_distribution"],
                uncertainty_settings=summary["uncertainty_settings"])
    rows = []
    for strategy in strategies:
        metrics = summary["scoreboard"].get(strategy, {})
        row = dict(fold=membership["fold"], strategy=strategy, comparator_version=COMPARATOR_VERSION)
        row.update((key, metrics.get(key)) for key in _METRICS)
        row.update(planned_draws=len(draws), train_draws=len(membership["train_steps_dataset_index"]),
                   eval_first=draws[0], eval_last=draws[-1], control_seed=fold["uncertainty_settings"]["control_seed"])
        if not metrics:
            row.update(evaluated_draws=0, exposure="unknown", sample_status="empty",
                       verdict="UNCERTAIN", verdict_reason="No evaluated draws")
        if metrics.get("sample_status") != "valid":
            row.update(net_eur=None, edge_eur=None, realized_ge_H_rate=None)
        if not metrics.get("calibration_available"):
            row.update(qany_ece=None, qany_brier=None)
        for key, value in row.items():
            if isinstance(value, float) and not math.isfinite(value):
                row[key] = None
        rows.append(row)
    return fold, rows


def _write_completed(root: Path, invocation: str, report: dict) -> Path:
    """Only the final JSON rename makes the invocation visible to summary discovery."""
    path = root / f"walkforward_summary_{invocation}.json"
    csv = path.with_suffix(".csv")
    report["csv"] = csv.name
    content = json.dumps(report, indent=2, allow_nan=False)
    csv_tmp = csv.with_suffix(".csv.tmp")
    pd.DataFrame(report["rows"]).to_csv(csv_tmp, index=False, encoding="utf-8")
    csv_tmp.replace(csv)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(content, encoding="utf-8")
    temp.replace(path)
    return path


def publish_walkforward(cfg, invocation, run_id, grid_hash, plan, completed):
    strategies = sorted("evolutionary" if s == "evo" else s for s in cfg.which_optimizers())
    folds, rows = [], []
    for membership, provenance, path in completed:
        fold, records = _read_fold(cfg.opt_dir, membership, provenance, path, strategies)
        folds.append(fold)
        rows.extend(records)

    aggregates = []
    for strategy in strategies:
        subset = [r for r in rows if r["strategy"] == strategy]
        edges = []
        observed = 0
        for row in subset:
            edge = row["edge_eur"]
            measured = edge is not None and math.isfinite(edge)
            observed += int(measured)
            if not measured:
                reason = "unavailable edge"
            elif row["exposure"] != "matched" or row["evaluated_draws"] != cfg.fold_eval_size:
                reason = "incomplete or unequal exposure"
            else:
                reason = None
                edges.append(edge)
            row.update(included=reason is None, exclusion_reason=reason)
        aggregates.append(dict(strategy=strategy, planned_folds=len(subset), observed_folds=observed,
                               included_folds=len(edges), **edge_statistics(edges)))
    planned = [fold["fold"] for fold in plan.get("folds", folds)]
    evaluation = evaluate_strategies(rows, planned, strategies, max_width_per_draw=cfg.max_edge_width_per_draw,
                                     max_ece=cfg.max_edge_ece)
    seed_summary = summarize_seed_check(cfg, [(f["fold"], len(f["eval_steps_dataset_index"]),
                                               f.pop("strategy_seed_observations", {})) for f in folds])
    return _write_completed(cfg.opt_dir, invocation, dict(
        comparator_version=COMPARATOR_VERSION, validation="walk-forward", run_id=invocation, grid_run_id=run_id, expanded_grid_sha256=grid_hash,
        train_size=cfg.fold_train_size, eval_size=cfg.fold_eval_size, dropped_tail=plan["dropped_tail"],
        folds=folds, rows=rows, aggregates=aggregates, strategy_evaluation=evaluation, seed_sensitivity=seed_summary,
    ))
