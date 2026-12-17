# -----------------------
# opt/opt_diagnostics.py
# -----------------------
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from dynamix.atomic_output import write_atomic_text
from dynamix.detector_status import instrument_status

from .opt_config import COMPARATOR_VERSION, SELECTION_POLICY, OptConfig
from .opt_uncertainty import bootstrap_intervals, classify_edge
from .opt_calibration import (
    brier_score,
    expected_calibration_error,
    calibration_table,
    reliability_plot_html,
    qany_calibration,
)


def build_strategy_scoreboard(
    diag_df: pd.DataFrame,
    *,
    baseline: Dict[str, Any] | None = None,
    n_bins: int = 10,
    seed: int = 123,
    eval_steps: List[int] | None = None,
    distribution: Dict[str, Any] | None = None,
    max_width_per_draw: float = 1.0,
    max_ece: float = 0.10,
) -> Dict[str, Dict[str, Any]]:
    """E1.4 — per-strategy honest verdict: did it beat random, and does it make money?

    For each optimizer in ``diag_df`` returns:
      - ``realized_ge_H_rate`` — fraction of EVAL draws reaching the hit threshold,
      - ``base_rate_ge_H``     — same rate for the random-ticket control (E1.2),
      - ``qany_ece`` / ``qany_brier`` — calibration of the predicted q_any (E1.3),
      - ``net_eur``            — realized net EUR (sum of per-draw profit),
      - ``baseline_net_eur``   — the control's net EUR,
      - ``edge_eur``           — ``net_eur - baseline_net_eur`` (the headline number).

    ``baseline`` is the dict from ``random_ticket_baseline`` (its ``net_eur`` and, for the base
    rate, ``best_hits_per_draw``); when absent the control terms are zero.
    """
    board: Dict[str, Dict[str, Any]] = {}
    if diag_df is None or diag_df.empty:
        return board

    diag_df = diag_df.reset_index(drop=True)
    df = diag_df.copy()
    df["q_any"] = pd.to_numeric(df["q_any"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    df["success_ge_H"] = pd.to_numeric(df["success_ge_H"], errors="coerce").fillna(0).astype(int)
    df["profit"] = pd.to_numeric(df["profit"], errors="coerce").fillna(0.0)
    df["hit_threshold"] = pd.to_numeric(df["hit_threshold"], errors="coerce").fillna(0).astype(int)

    base = baseline or {}
    base_net = float(base.get("net_eur", 0.0))
    base_hits = [int(h) for h in base.get("best_hits_per_draw", [])]

    for opt, g in df.groupby("optimizer", dropna=False):
        H = int(g["hit_threshold"].max()) if len(g) else 0
        realized_rate = float(g["success_ge_H"].mean())
        calib = qany_calibration(
            g["q_any"].tolist(), g["success_ge_H"].tolist(), n_bins=int(n_bins)
        )
        net = float(g["profit"].sum())
        base_rate = (
            float(sum(1 for h in base_hits if h >= H) / len(base_hits)) if base_hits else 0.0
        )
        board[str(opt)] = {
            "realized_ge_H_rate": float(realized_rate),
            "base_rate_ge_H": float(base_rate),
            "qany_ece": float(calib["qany_ece"]),
            "qany_brier": float(calib["qany_brier"]),
            "net_eur": float(net),
            "baseline_net_eur": float(base_net),
            "edge_eur": float(net - base_net),
        }
        source = diag_df.loc[g.index]
        observations = source.to_dict("records")
        control_rows = base.get("observations", [])
        if eval_steps is not None and {r.get("dataset_index") for r in observations} != set(eval_steps):
            control_rows = []
        try:
            intervals = bootstrap_intervals(observations, seed=seed, control_rows=control_rows)
            sample_status = "valid"
        except ValueError:
            intervals = bootstrap_intervals([], seed=seed)
            sample_status = "invalid"
        tickets = pd.to_numeric(source.get("tickets_count", pd.Series(dtype=float)), errors="coerce")
        ids = source.get("dataset_index", pd.Series(dtype=int))
        planned_k = base.get("n_tickets")
        valid_tickets = (len(tickets) == len(g) and np.isfinite(tickets).all()
                         and tickets.ge(0).all() and tickets.mod(1).eq(0).all())
        exposure = "unknown"
        if eval_steps is not None and planned_k is not None:
            matches = (base.get("draws") == len(eval_steps) and len(ids) == len(eval_steps)
                       and set(ids) == set(eval_steps)
                       and len(tickets) == len(g) and tickets.eq(planned_k).all())
            exposure = "matched" if matches else "mismatched"
        rank = None
        if exposure == "matched" and sample_status == "valid" and distribution:
            totals = np.asarray(distribution["net_eur_by_seed"], dtype=float)
            if totals.size and np.isfinite(totals).all():
                rank = float(100 * (np.sum(totals < net) + 0.5 * np.sum(totals == net)) / totals.size)
        board[str(opt)].update(intervals, baseline_percentile=rank,
                               sample_status=sample_status, exposure=exposure,
                               evaluated_draws=int(ids.nunique()),
                               planned_draws=len(eval_steps) if eval_steps is not None else None,
                               actual_tickets=int(tickets.sum()) if valid_tickets else None,
                               control_tickets_per_draw=planned_k, baseline_rate_threshold=H)
        probabilities = pd.to_numeric(source["q_any"], errors="coerce")
        ece = calib["qany_ece"] if probabilities.between(0, 1).all() and probabilities.notna().all() else None
        label, reason = classify_edge(intervals["edge_eur_ci_low"], intervals["edge_eur_ci_high"],
                                      draws=len(g), exposure=exposure, ece=ece, sample_status=sample_status,
                                      max_width_per_draw=max_width_per_draw, max_ece=max_ece)
        board[str(opt)].update(verdict=label, verdict_reason=reason, calibration_available=ece is not None)
    return board

def ensure_dirs(cfg: OptConfig) -> None:
    for d in [cfg.opt_dir, cfg.state_dir, cfg.diag_dir, cfg.diag_history_dir, cfg.graphs_dir]:
        d.mkdir(parents=True, exist_ok=True)

def _now_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def write_diagnostics_current_and_history(cfg: OptConfig, opt_run_id: str, grid_run_id: str, diag_rows: List[Dict[str, Any]]) -> pd.DataFrame:
    run_stamp = _now_stamp()

    df = pd.DataFrame(diag_rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            "optimizer","dataset_index","tickets_count","tickets","q_per_ticket","q_any",
            "hit_threshold","realized_max_hits","success_ge_H","profit","arm"
        ])

    current = cfg.diag_dir / "diagnostics_current.csv"
    current.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(current, index=False, encoding="utf-8")

    hist = cfg.diag_history_dir / f"diagnostics_{opt_run_id}_{grid_run_id}_{run_stamp}.csv"
    df.to_csv(hist, index=False, encoding="utf-8")

    return df

def write_calibration_current_and_history(cfg: OptConfig, opt_run_id: str, grid_run_id: str, diag_df: pd.DataFrame) -> pd.DataFrame:
    run_stamp = _now_stamp()

    if diag_df.empty:
        cal = pd.DataFrame()
    else:
        # Portfolio-level calibration: q_any -> success_ge_H
        cal = calibration_table(
            diag_df,
            p_col="q_any",
            y_col="success_ge_H",
            n_bins=int(cfg.calibration_bins),
            by_cols=["optimizer","hit_threshold"],
        )

    current = cfg.diag_dir / "calibration_current.csv"
    cal.to_csv(current, index=False, encoding="utf-8")

    hist = cfg.diag_history_dir / f"calibration_{opt_run_id}_{grid_run_id}_{run_stamp}.csv"
    cal.to_csv(hist, index=False, encoding="utf-8")

    # Write reliability plots per optimizer/H
    if not cal.empty:
        for (opt, H), g in cal.groupby(["optimizer","hit_threshold"], dropna=False):
            out = cfg.graphs_dir / f"reliability_{str(opt)}_H{int(H)}_current.html"
            reliability_plot_html(
                g.sort_values("bin_lo").reset_index(drop=True),
                title=f"{cfg.reliability_plot_title} | optimizer={opt} | H={int(H)}",
                out_path=out,
                series_name=str(opt),
            )

    return cal


def equity_evidence(diag_df, scoreboard, events, ticket_cost, band):
    """Snapshot EVAL observations in planned order before diagnostics can be replaced."""
    strategies = {}
    for strategy, metrics in scoreboard.items():
        if strategy in ("naive_greedy", "analytic_reference"):
            continue
        rows = diag_df.loc[diag_df["optimizer"] == strategy]
        if (metrics.get("sample_status") != "valid" or "tickets_count" not in rows or len(rows) != len(events)
                or set(rows.dataset_index) != set(events)):
            strategies[strategy] = {"reason": "Incomplete or invalid EVAL observations."}
            continue
        aligned = rows.set_index("dataset_index").loc[events]
        net = pd.to_numeric(aligned["profit"], errors="coerce")
        tickets = pd.to_numeric(aligned["tickets_count"], errors="coerce")
        cost = tickets * ticket_cost
        if (not np.isfinite(net).all() or not np.isfinite(cost).all()
                or not tickets.ge(0).all() or not tickets.mod(1).eq(0).all()
                or not np.isclose(net.sum(), metrics["net_eur"], rtol=1e-12, atol=1e-9)
                or int(tickets.sum()) != metrics["actual_tickets"]):
            strategies[strategy] = {"reason": "EVAL profit or ticket counts do not match the saved scoreboard."}
            continue
        strategies[strategy] = dict(net=net.tolist(), cost=cost.cumsum().tolist())
    return dict(version=1, events=events, strategies=strategies, band=band)


def write_final_summary(
    cfg: OptConfig,
    opt_run_id: str,
    grid_run_id: str,
    grid_fp: Dict[str, Any],
    slice_info: Dict[str, Any],
    results: Dict[str, Any],
    diag_df: pd.DataFrame,
    calib_df: pd.DataFrame,
    baseline: Dict[str, Any] | None = None,
    distribution: Dict[str, Any] | None = None,
    control_seed: int | None = None,
    seed_sensitivity: Dict[str, Any] | None = None,
    naive_control: Dict[str, Any] | None = None,
    experiment_identity: str | None = None,
    analytic_control: Dict[str, Any] | None = None,
    coverage_evidence: Dict[str, Any] | None = None,
    equity_band: Dict[str, Any] | None = None,
) -> Dict[str, Dict[str, Any]]:
    # Honest EV/ROI + calibration scoreboard (E1.4): per-strategy verdict vs. random control.
    scoreboard = build_strategy_scoreboard(
        diag_df, baseline=baseline, n_bins=int(cfg.calibration_bins),
        seed=cfg.seed, eval_steps=slice_info.get("eval_steps_dataset_index"), distribution=distribution,
        max_width_per_draw=getattr(cfg, "max_edge_width_per_draw", 1.0),
        max_ece=getattr(cfg, "max_edge_ece", 0.10),
    )

    if analytic_control is not None:
        for metrics in scoreboard.values():
            if metrics["actual_tickets"] is not None:
                metrics["cost_eur"] = metrics["actual_tickets"] * cfg.ticket_cost_eur
            if analytic_control["status"] != "measured":
                result = "unavailable: " + analytic_control["reason"]
            elif (analytic_control["eval_draw_ids"] != slice_info.get("eval_steps_dataset_index")
                  or analytic_control["payout_by_hits"] != cfg.payout_by_hits
                  or analytic_control["ticket_cost_eur"] != cfg.ticket_cost_eur
                  or not np.isclose(analytic_control["cost_eur"], analytic_control["actual_tickets"] * cfg.ticket_cost_eur,
                                    rtol=1e-12, atol=1e-9)
                  or analytic_control["exposure"] != "matched" or metrics["exposure"] != "matched"
                  or metrics["sample_status"] != "valid"
                  or metrics["actual_tickets"] != analytic_control["actual_tickets"]):
                result = "unavailable: differing draws, stakes, paytable or invalid sample"
            else:
                delta = metrics["net_eur"] - analytic_control["net_eur"]
                result = "higher" if delta > 0 else ("tied" if delta == 0 else "lower")
                metrics["observed_net_minus_analytic_eur"] = delta
            metrics["analytic_comparison"] = result

    if naive_control is not None:
        for metrics in scoreboard.values():
            if naive_control["status"] != "measured":
                comparison = "unavailable: " + naive_control["reason"]
            elif (naive_control["exposure"] != "matched" or metrics["exposure"] != "matched"
                  or metrics["sample_status"] != "valid"):
                comparison = "unavailable: unmatched exposure or incomplete strategy sample"
            else:
                delta = metrics["net_eur"] - naive_control["net_eur"]
                comparison = "tied" if delta == 0 else ("higher" if delta > 0 else "lower")
                metrics["observed_net_minus_naive_eur"] = delta
            metrics["naive_comparison"] = comparison
        scoreboard["naive_greedy"] = naive_control
    if analytic_control is not None:
        scoreboard["analytic_reference"] = analytic_control

    # Calibration metrics (overall, by optimizer/H)
    metrics = {}
    if not diag_df.empty:
        diag_df2 = diag_df.copy()
        diag_df2["q_any"] = pd.to_numeric(diag_df2["q_any"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
        diag_df2["success_ge_H"] = pd.to_numeric(diag_df2["success_ge_H"], errors="coerce").fillna(0).astype(int)

        overall_brier = brier_score(diag_df2["success_ge_H"].to_numpy(), diag_df2["q_any"].to_numpy())
        overall_ece = expected_calibration_error(diag_df2["success_ge_H"].to_numpy(), diag_df2["q_any"].to_numpy(), n_bins=int(cfg.calibration_bins))
        metrics["overall"] = {"brier": float(overall_brier), "ece": float(overall_ece)}

        by = {}
        for (opt, H), g in diag_df2.groupby(["optimizer","hit_threshold"], dropna=False):
            b = brier_score(g["success_ge_H"].to_numpy(), g["q_any"].to_numpy())
            e = expected_calibration_error(g["success_ge_H"].to_numpy(), g["q_any"].to_numpy(), n_bins=int(cfg.calibration_bins))
            by[f"{opt}|H{int(H)}"] = {"brier": float(b), "ece": float(e), "n": int(len(g))}
        metrics["by_optimizer_H"] = by

    summary = {
        "detector_calibration": instrument_status(),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "comparator_version": COMPARATOR_VERSION,
        "selection_policy": SELECTION_POLICY,
        "cross_fold_status": "fold_component" if getattr(cfg, "validation", None) == "walk-forward"
                             else "single_split",
        "opt_run_id": opt_run_id,
        "grid_run_id": grid_run_id,
        "code_version": cfg.code_version,
        "config_identity": cfg.config_identity(),
        "grid_fingerprint": grid_fp,
        "slice": slice_info,
        "results": results,
        "scoreboard": scoreboard,
        "baseline": baseline or {},
        "baseline_distribution": distribution,
        "uncertainty_settings": {
            "control_seed": control_seed if baseline else None,
            "distribution_first_seed": 0 if distribution else None,
            "distribution_seeds": distribution["n_seeds"] if distribution else None,
            "bootstrap_seed": cfg.seed, "bootstrap_resamples": 2000,
            "edge_interval": "bootstrap of strategy minus control profit paired by dataset_index",
            "confidence_level": 0.95, "quantile_method": "linear",
            "expand_to_observed_point": True,
            "minimum_draws_for_positive_label": 10,
            "max_edge_width_per_draw": getattr(cfg, "max_edge_width_per_draw", 1.0),
            "max_edge_ece": getattr(cfg, "max_edge_ece", 0.10),
        },
        "diagnostics": {
            "diagnostics_csv": str(cfg.diag_dir / "diagnostics_current.csv"),
            "calibration_csv": str(cfg.diag_dir / "calibration_current.csv"),
            "graphs_dir": str(cfg.graphs_dir),
            "n_diag_rows": int(len(diag_df)) if diag_df is not None else 0,
            "n_calibration_rows": int(len(calib_df)) if calib_df is not None else 0,
            "calibration_metrics": metrics,
        },
    }

    if experiment_identity is not None:
        summary["permutation_experiment_identity"] = experiment_identity
    if coverage_evidence:
        summary.update(coverage_evidence)
    if equity_band is not None:
        summary["equity"] = equity_evidence(diag_df, scoreboard, slice_info["eval_steps_dataset_index"],
                                           cfg.ticket_cost_eur, equity_band)
    if seed_sensitivity is not None:
        summary["seed_sensitivity"] = seed_sensitivity
    text = json.dumps(summary, indent=2)
    write_atomic_text(cfg.opt_dir / "summary_current.json", text)

    hist = cfg.opt_dir / f"summary_{opt_run_id}_{grid_run_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    write_atomic_text(hist, text)
    return scoreboard
