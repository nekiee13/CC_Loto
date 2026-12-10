"""Replay strategy RNGs on an already fitted Stage 3 evaluation slice."""
from __future__ import annotations

from dataclasses import replace
from math import fsum, isfinite
from statistics import pvariance, pstdev

import pandas as pd

from .opt_diagnostics import build_strategy_scoreboard
from .opt_stability import evaluate_strategies
from .opt_strategies import run_bandit, run_evolutionary


def _net_at_matched_exposure(rows, eval_steps, tickets_per_draw):
    """Return one measured net only for the precise primary draw and ticket schedule."""
    if [row["dataset_index"] for row in rows] != list(eval_steps):
        raise ValueError("missing, reordered or duplicate evaluation draws")
    if any(row["tickets_count"] != tickets_per_draw for row in rows):
        raise ValueError("ticket exposure differs from the planned control")
    profits = [row["profit"] for row in rows]
    if not profits or not all(isfinite(value) for value in profits):
        raise ValueError("unavailable portfolio profit")
    return fsum(profits)


def replay_slice(cfg, seeds, grid, engine, train_steps, eval_steps, primary_rows, primary_seed,
                 *, resumed=False, baseline=None):
    """Compute per-seed observations without checkpoint, fit, bootstrap or control writes."""
    observations = {}
    for selection in sorted(cfg.which_optimizers() & {"bandit", "evo"}):
        strategy = "evolutionary" if selection == "evo" else selection
        samples = []
        for seed in seeds:
            sample = dict(seed=seed, net_eur=None, reason=None)
            try:
                cached_primary = seed == cfg.seed
                if cached_primary:
                    if seed != primary_seed:
                        raise ValueError("checkpoint strategy seed differs from the requested primary seed")
                    rows = [row for row in primary_rows if row["optimizer"] == strategy]
                if not cached_primary or resumed:
                    replica_cfg = replace(cfg, seed=seed, seed_check=None)
                    args = replica_cfg, "seed-check", {}, grid, engine, eval_steps
                    if selection == "bandit":
                        replica = run_bandit(*args)
                    else:
                        replica = run_evolutionary(*args, train_steps)
                    if cached_primary and rows != replica.diag_rows:
                        raise ValueError("resumed primary draws differ from a fresh strategy replay")
                    rows = replica.diag_rows
                sample["net_eur"] = _net_at_matched_exposure(rows, eval_steps, cfg.max_tickets_per_draw)
                if baseline is not None and cfg.validation == "walk-forward":
                    board = build_strategy_scoreboard(pd.DataFrame(rows), baseline=baseline, seed=cfg.seed,
                                                      eval_steps=eval_steps, n_bins=cfg.calibration_bins,
                                                      max_width_per_draw=cfg.max_edge_width_per_draw,
                                                      max_ece=cfg.max_edge_ece)
                    metric = board[strategy]
                    sample["fold_metrics"] = {key: metric[key] for key in
                                              ("edge_eur", "edge_eur_ci_low", "edge_eur_ci_high", "evaluated_draws",
                                               "sample_status", "exposure", "calibration_available", "qany_ece")}
                    if not metric["calibration_available"]:
                        sample["fold_metrics"]["qany_ece"] = None
            except Exception as exc:
                # The primary evaluation succeeded. Keep the failed observation
                # identifiable and let other seeds and strategies finish.
                sample["reason"] = f"{type(exc).__name__}: {exc}"
                sample["net_eur"] = None
            samples.append(sample)
        observations[strategy] = samples
    return observations


def summarize_seed_check(cfg, slices):
    """Combine the same planned draws for each seed. Incomplete samples cannot yield dispersion."""
    count = getattr(cfg, "seed_check", None)
    seeds = list(range(cfg.seed, cfg.seed + count)) if count else []
    strategies = {}
    threshold = 0.05
    total_draws = sum(size for _, size, _ in slices)
    report = dict(requested_count=count or 0, seeds=seeds, evaluated_draws=total_draws,
                  threshold_sd_eur_per_draw=threshold, variance_units="EUR²", sd_units="EUR/draw",
                  normalized_variance_units="(EUR/draw)²", variance_estimator="population",
                  observation="sum of strategy net EUR over all planned EVAL draws",
                  primary_seed=cfg.seed, advisory=True, strategies=strategies)
    for selection in sorted(cfg.which_optimizers()):
        strategy = "evolutionary" if selection == "evo" else selection
        samples = []
        detail = dict(requested_count=count or 0, completed_count=0, observations=samples, variance_eur2=None,
                      variance_eur2_per_draw2=None,
                      sd_eur_per_draw=None, eligibility_flipped=None, gate_flips=None, reason=None)
        strategies[strategy] = detail
        if selection not in {"bandit", "evo"} or not count:
            detail["status"] = "not_applicable" if selection not in {"bandit", "evo"} else "not_requested"
            continue
        for i, seed in enumerate(seeds):
            obs = dict(seed=seed, net_eur=None, net_eur_per_draw=None, eligible=None, gates=None, folds=[])
            samples.append(obs)
            rows, totals = [], []
            for fold, draws, measured in slices:
                entry = measured[strategy][i]
                obs["folds"].append(dict(fold=fold, draws=draws, **entry))
                if entry["seed"] != seed or entry["net_eur"] is None:
                    continue
                totals.append(entry["net_eur"])
                if "fold_metrics" in entry:
                    rows.append(dict(fold=fold, planned_draws=draws, strategy=strategy, included=True,
                                     **entry["fold_metrics"]))
            if not total_draws or len(totals) != len(slices):
                continue
            try:
                obs["net_eur"] = fsum(totals)
            except OverflowError:
                obs["reason"] = "Total net exceeds the numeric range."
                continue
            obs["net_eur_per_draw"] = obs["net_eur"] / total_draws
            detail["completed_count"] += 1
            if cfg.validation == "walk-forward" and len(rows) == len(slices) and len(rows) >= 2:
                (candidate,) = evaluate_strategies(rows, [r["fold"] for r in rows], [strategy],
                                                   max_width_per_draw=cfg.max_edge_width_per_draw,
                                                   max_ece=cfg.max_edge_ece)["candidates"]
                obs.update(eligible=candidate["eligible"], score=candidate["score"],
                           positive_votes=candidate["positive_votes"],
                           gates={k: g["passed"] for k, g in candidate["gates"].items()})
        if detail["completed_count"] != count:
            detail.update(status="incomplete", reason="Some seeds lack comparable results on all planned draws.")
            continue
        nets = [s["net_eur"] for s in samples]
        try:
            detail["variance_eur2"] = pvariance(nets)
            sd = pstdev(nets) / total_draws
        except OverflowError:
            detail.update(status="unavailable", reason="Dispersion exceeds the numeric range.")
            continue
        detail.update(sd_eur_per_draw=sd, variance_eur2_per_draw2=detail["variance_eur2"] / total_draws**2,
                      status="SEED_SENSITIVE" if sd > threshold else "within_threshold")
        primary = samples[0]
        if all(s["gates"] is not None for s in samples):
            detail["eligibility_flipped"] = any(s["eligible"] != primary["eligible"] for s in samples)
            detail["gate_flips"] = {gate: [s["seed"] for s in samples if s["gates"][gate] != passed]
                                    for gate, passed in primary["gates"].items()}
    return report
