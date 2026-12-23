# -----------------------
# orchestrator.py
# -----------------------
from __future__ import annotations

import hashlib
import json
import logging
import sys
import time
from datetime import datetime
from dataclasses import replace
from functools import partial
from uuid import uuid4
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd

from opt.opt_config import SELECTION_POLICY, build_config, parse_args
from opt.opt_data import compute_grid_fingerprint, list_run_ids, load_statgrid_run, plan_walk_forward, resolve_slices
from opt.opt_diagnostics import (
    ensure_dirs,
    write_calibration_current_and_history,
    write_diagnostics_current_and_history,
    write_final_summary,
)
from opt.opt_engine import ConditionalProbEngine, Ticket as Ticket
from opt.opt_features import build_truth_history_tables
from opt.opt_state import load_state_or_init, save_state, validate_resume_or_fail
from opt.opt_permutation import expanded_grid_digest, experiment, run_permutation

# Strategy runners (optimize action)
from opt.opt_strategies import (
    compute_portfolio_economics,
    realized_hits,
    run_bandit,
    run_evolutionary,
    run_greedy,
    run_milp,
    build_value_pools_from_grid,
    evaluation_truth,
    random_ticket_baseline,
    baseline_distribution,
)

# Forecast selection helpers (forecast action)
from opt.opt_strategies import (
    select_milp_sum_q,
    select_portfolio_greedy,
    tickets_to_str,
    list_to_str,
)

# Option B: build next-step candidate grid inside Orchestrator by reusing the forecast-collection
# logic (extracted to dynamix.candidate_grid in E4). If the environment lacks some forecast
# models, the collector logs warnings and continues best-effort.
from dynamix import data_utils as DU  # type: ignore
from dynamix.atomic_output import write_atomic_text
from dynamix.progress import emit_progress
from dynamix.run_audit import artifact_id, audit_attempt, current_attempt, model_families
from dynamix.candidate_grid import (  # type: ignore
    collect_model_forecasts_for_step,
    build_candidate_grid_rows,
)

# Progress/status output for long optimize/forecast runs goes through this logger (E8.1).
# Messages carry their own "[OPT] " prefix, so the handler formatter is bare "%(message)s"
# to keep console output identical to the previous print()s while gaining level control.
log = logging.getLogger("dynamix.opt")


def _setup_opt_logging(quiet: bool = False) -> None:
    """Attach a stdout console handler and map --quiet to a log level (idempotent)."""
    log.setLevel(logging.WARNING if quiet else logging.INFO)
    if not any(getattr(h, "_dynamix_opt", False) for h in log.handlers):
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter("%(message)s"))
        h._dynamix_opt = True  # marker so repeated calls don't stack handlers
        log.addHandler(h)
    log.propagate = False


def _fmt_hms(seconds: float) -> str:
    s = max(0.0, float(seconds))
    hh = int(s // 3600)
    mm = int((s % 3600) // 60)
    ss = int(s % 60)
    if hh > 0:
        return f"{hh:d}:{mm:02d}:{ss:02d}"
    return f"{mm:d}:{ss:02d}"


def _print_header(cfg) -> None:
    action = getattr(cfg, "action", "optimize")
    log.info("[OPT] =============================================================")
    log.info("[OPT] Orchestrator starting")
    log.info(f"[OPT] action={action} | optimizer={cfg.optimizer} | resume={cfg.resume} | run_id={cfg.grid_run_id}")
    if hasattr(cfg, "slice_mode"):
        log.info(f"[OPT] slice_mode={cfg.slice_mode}")
    log.info("[OPT] =============================================================")


def _print_slice_summary(slice_info: Dict[str, Any]) -> None:
    train_steps = slice_info.get("train_steps_dataset_index", []) or []
    eval_steps = slice_info.get("eval_steps_dataset_index", []) or []
    mode = slice_info.get("slice_mode", "pos")

    def _first_last(xs: List[int]) -> str:
        if not xs:
            return "first=NA last=NA"
        return f"first={int(xs[0])} last={int(xs[-1])}"

    log.info(f"[OPT] Slice resolved (mode={mode}):")
    log.info(f"      TRAIN steps: {len(train_steps):,d} | {_first_last(train_steps)}")
    log.info(f"      EVAL  steps: {len(eval_steps):,d} | {_first_last(eval_steps)}")


def _print_scoreboard_verdict(board, cfg) -> None:
    """Print the honest EV/ROI + calibration verdict (E1.4). Skipped under --quiet.

    The same numbers are always persisted to summary_current.json regardless of this print.
    """
    if bool(getattr(cfg, "quiet", False)):
        return
    if not board:
        return

    log.info("")
    log.info("[OPT] ===== SCOREBOARD (honest verdict on EVAL) =====")
    log.info(
        "[OPT] strategy        net_eur  baseline   edge_eur   >=H rate  base_rate  q_any ECE"
    )
    for opt in sorted(board.keys()):
        r = board[opt]
        if r.get("role") == "descriptive_control":
            label = "Analytic reference" if opt == "analytic_reference" else "Naive-only greedy control"
            if r["status"] == "measured":
                log.info("[OPT] %s: net EUR %.2f, cost EUR %.2f, exposure %s",
                         label, r["net_eur"], r["cost_eur"], r["exposure"])
            else:
                log.info("[OPT] %s unavailable: %s", label, r["reason"])
            continue
        if "analytic_comparison" in r:
            log.info("[OPT] %s versus analytic reference on EVAL: %s", opt, r["analytic_comparison"])
        if "naive_comparison" in r:
            log.info("[OPT] %s versus naive-only greedy on EVAL: %s", opt, r["naive_comparison"])
        verdict = r["verdict"]
        calibration = f"{r['qany_ece']:9.4f}" if r["calibration_available"] else "      N/A"
        if r["sample_status"] != "valid":
            log.info(f"[OPT] {opt:<12} strategy measurements unavailable  [{verdict}]")
            continue
        log.info(
            f"[OPT] {opt:<12} {r['net_eur']:9.2f} {r['baseline_net_eur']:9.2f} "
            f"{r['edge_eur']:10.2f}  {r['realized_ge_H_rate']:8.3f} {r['base_rate_ge_H']:9.3f} "
            f"{calibration}  [{verdict}]"
        )
    log.info(f"[OPT] Edge is paired by EVAL draw against the seed-{cfg.seed} random control. "
             "A positive edge can accompany a net loss.")


def _print_slice_interpretation(*, slice_info: Dict[str, Any], cfg, steps_all: List[int]) -> None:
    """
    Explicitly show how raw CLI slicing flags were interpreted.

    Examples required:
      - “train_end interpreted as position=509 ⇒ dataset_index=558”
      - “eval_start interpreted as position=510 ⇒ dataset_index=559”
    """
    mode = str(slice_info.get("slice_mode", "pos")).lower().strip()
    steps = [int(x) for x in steps_all]

    def idx_at_pos_1based(p: int) -> str:
        if 1 <= int(p) <= len(steps):
            return str(int(steps[int(p) - 1]))
        return "OUT_OF_RANGE"

    def idx_ge(v: int) -> str:
        return f"dataset_index>= {int(v)}"

    def idx_le(v: int) -> str:
        return f"dataset_index<= {int(v)}"

    lines: List[str] = []
    if getattr(cfg, "train_end_step", None) is not None:
        if mode == "pos":
            p = int(slice_info.get("train_end_step_pos", 0))
            lines.append(f"      train_end interpreted as position={p} ⇒ dataset_index={idx_at_pos_1based(p)}")
        else:
            lines.append(f"      train_end interpreted as index={int(cfg.train_end_step)} ⇒ {idx_le(int(cfg.train_end_step))}")

    if getattr(cfg, "eval_start_step", None) is not None:
        if mode == "pos":
            p = int(slice_info.get("eval_start_step_pos", 0))
            lines.append(f"      eval_start interpreted as position={p} ⇒ dataset_index={idx_at_pos_1based(p)}")
        else:
            lines.append(f"      eval_start interpreted as index={int(cfg.eval_start_step)} ⇒ {idx_ge(int(cfg.eval_start_step))}")

    if getattr(cfg, "eval_end_step", None) is not None:
        if mode == "pos":
            p = int(slice_info.get("eval_end_step_pos", 0))
            lines.append(f"      eval_end interpreted as position={p} ⇒ dataset_index={idx_at_pos_1based(p)}")
        else:
            lines.append(f"      eval_end interpreted as index={int(cfg.eval_end_step)} ⇒ {idx_le(int(cfg.eval_end_step))}")

    if lines:
        log.info("[OPT] Slice interpretation:")
        for ln in lines:
            log.info(ln)


def _resolve_latest_grid_run_id(cfg) -> Tuple[str, Any]:
    """
    Resolve cfg.grid_run_id (supports 'latest') and return:
      (run_id_resolved, cfg_updated)
    """
    run_id = str(cfg.grid_run_id)
    if run_id.lower().strip() != "latest":
        return run_id, cfg

    ids = list_run_ids(cfg)
    if not ids:
        raise FileNotFoundError(f"No StatGrid runs found under: {cfg.exports_dir}")
    run_id = ids[-1]
    cfg2 = cfg.with_grid_run_id(run_id)
    return run_id, cfg2


def _fit_engine_from_grid(
    *,
    cfg,
    run_id: str,
    grid: pd.DataFrame,
    train_steps: List[int],
) -> Tuple[ConditionalProbEngine, Any]:
    """
    Build leakage-safe truth tables on TRAIN only and fit ConditionalProbEngine.
    Returns (engine, truth_tables).
    """
    log.info("[OPT] Building truth history tables (TRAIN only, leakage-safe)...")
    t_truth = time.monotonic()
    truth_tables = build_truth_history_tables(
        grid=grid,
        ts_list=cfg.ts_list,
        steps_ordered=sorted([int(x) for x in train_steps]),
    )
    log.info(
        f"[OPT] Truth tables built: n_steps={truth_tables.n_steps} (elapsed={_fmt_hms(time.monotonic() - t_truth)})"
    )

    log.info("[OPT] Fitting conditional probability model on TRAIN...")
    t_fit = time.monotonic()
    engine = ConditionalProbEngine(cfg, truth_tables)
    engine.fit_on_train(grid, train_steps=train_steps)
    log.info(f"[OPT] Model fit complete (elapsed={_fmt_hms(time.monotonic() - t_fit)})")
    return engine, truth_tables


def _build_next_step_candidate_grid_via_stat(
    *,
    cfg,
    forecast_horizon: int = 1,
) -> Tuple[pd.DataFrame, int, int]:
    """
    Option B: Build a next-step candidate grid inside Orchestrator, without StatGrid.

    Returns:
      (step_df, forecast_dataset_index, n_obs)

    Notes:
      - Uses DU.load_lottery_data() to load current DATA.csv-backed ts_df
      - Forecasts only the next step (dataset_index = n_obs)
      - Produces rows compatible with StatGrid schema subset required by optimizer:
            dataset_index, ts, model, rounding_id, pred, rounded, true, hit, abs_err
      - Because truth is unknown for next step:
            true=0, hit=0, abs_err=0 (tie-breaker safe)
    """
    # Load current data (user manually updates DATA.csv over time)
    _arr, _dates, ts_df = DU.load_lottery_data()  # type: ignore[attr-defined]
    if not isinstance(ts_df, pd.DataFrame) or ts_df.empty:
        raise ValueError("DU.load_lottery_data() returned empty ts_df; cannot forecast.")

    try:
        ts_df = ts_df.sort_index()
    except Exception:
        pass

    # Ensure columns
    for ts in cfg.ts_list:
        if ts not in ts_df.columns:
            raise ValueError(f"DATA is missing required TS column: {ts}")

    n_obs = int(ts_df.shape[0])
    forecast_dataset_index = n_obs  # next step index position (consistent with Stat.py exporter)

    # History is all existing observations (exclusive of unknown future row)
    history_df = ts_df[cfg.ts_list].copy()

    # Use the forecast collector (best-effort; may skip models if unavailable).
    # executor=None => sequential execution in-process; 1 step only, so acceptable and avoids multiprocessing pitfalls.
    model_forecasts, worker_errors = collect_model_forecasts_for_step(
        history_df=history_df,
        executor=None,
        forecast_horizon=int(forecast_horizon),
    )

    if worker_errors:
        # Keep it explicit but non-fatal; forecast is best-effort.
        non_finite = sum(e.get("kind") == "non_finite_prediction" for e in worker_errors)
        log.warning(
            "[OPT][forecast] worker_errors=%d non_finite_predictions=%d; affected candidates skipped",
            len(worker_errors),
            non_finite,
        )

    # Dummy "true" row (unknown for next step). Must provide TS keys.
    true_row = pd.Series({ts: 0 for ts in cfg.ts_list})

    # Build candidate grid rows (ensures rounding modes consistent with StatGrid exports).
    # Many fields are not used by optimizer; still helpful for debugging.
    rows = build_candidate_grid_rows(
        run_id="forecast",
        export_mode="forecast",
        model_forecasts=model_forecasts,
        true_row=true_row,
        dataset_index=int(forecast_dataset_index),
        step_num=int(forecast_dataset_index),
        step_date="N/A",
        effective_window=0,
    )

    step_df = pd.DataFrame(rows)
    if step_df.empty:
        raise ValueError("Forecast candidate grid is empty. No model produced forecasts for required TS columns.")

    # Force required columns/types
    needed = ["dataset_index", "ts", "model", "rounding_id", "pred", "rounded", "true", "hit", "abs_err"]
    missing = [c for c in needed if c not in step_df.columns]
    if missing:
        raise ValueError(f"Forecast candidate grid missing required columns: {missing}")

    # Coerce types
    step_df["dataset_index"] = pd.to_numeric(step_df["dataset_index"], errors="coerce").fillna(forecast_dataset_index).astype(int)
    step_df["rounding_id"] = pd.to_numeric(step_df["rounding_id"], errors="coerce").fillna(0).astype(int)
    step_df["rounded"] = pd.to_numeric(step_df["rounded"], errors="coerce").fillna(0).astype(int)
    step_df["true"] = pd.to_numeric(step_df["true"], errors="coerce").fillna(0).astype(int)
    step_df["hit"] = pd.to_numeric(step_df["hit"], errors="coerce").fillna(0).astype(int)
    step_df["pred"] = pd.to_numeric(step_df["pred"], errors="coerce").astype(float)
    step_df["abs_err"] = pd.to_numeric(step_df["abs_err"], errors="coerce").fillna(0.0).astype(float)
    step_df["ts"] = step_df["ts"].astype(str)
    step_df["model"] = step_df["model"].astype(str)

    return step_df, int(forecast_dataset_index), int(n_obs)


def _forecast_tickets(
    *,
    cfg,
    engine: ConditionalProbEngine,
    step_df: pd.DataFrame,
    forecast_dataset_index: int,
) -> Dict[str, Any]:
    """
    Use the already-fit ConditionalProbEngine to generate up to N tickets for the next step.

    Selection policy:
      - Prefer MILP sum(Q) if pulp is available; otherwise greedy.
      - N defaults to cfg.max_tickets_per_draw (typically 5).
    """
    base = cfg.base_strategy_params()
    shortlist_m = int(base.get("shortlist_m", 10))
    beam = int(base.get("beam", 200))
    max_overlap_k = int(base.get("max_overlap_k", 3))
    hit_threshold = int(base.get("hit_threshold", 3))
    max_tickets = int(getattr(cfg, "max_tickets_per_draw", getattr(cfg, "max_tickets", 5)) or 5)

    # Build shortlists/pool
    shortlists = engine.build_shortlists_for_step(step_df, shortlist_m=shortlist_m)
    pool = engine.build_ticket_pool_beam(shortlists, beam=beam)

    # Selection (MILP preferred, auto-fallback to greedy if pulp missing)
    tickets, q_list, q_any = select_milp_sum_q(
        cfg,
        engine,
        pool,
        shortlists,
        max_tickets=max_tickets,
        max_overlap_k=max_overlap_k,
        hit_threshold=hit_threshold,
    )

    out = {
        "forecast_dataset_index": int(forecast_dataset_index),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "max_tickets": int(max_tickets),
        "max_overlap_k": int(max_overlap_k),
        "shortlist_m": int(shortlist_m),
        "beam": int(beam),
        "hit_threshold": int(hit_threshold),
        "tickets_count": int(len(tickets)),
        "tickets": [list(map(int, t)) for t in tickets],
        "tickets_str": tickets_to_str(tickets),
        "q_per_ticket": [float(x) for x in q_list],
        "q_per_ticket_str": list_to_str([float(x) for x in q_list]),
        "q_any": float(q_any),
        "note": "Ticket selection uses MILP-sum(Q) when pulp is available; otherwise falls back to greedy.",
    }
    return out


def _write_forecast_report(
    *,
    cfg,
    opt_run_id: str,
    report: Dict[str, Any],
) -> Path:
    """
    Persist forecast output under the optimizer state directory, which already exists and is run-scoped.
    """
    d = Path(cfg.state_dir) / str(opt_run_id)
    d.mkdir(parents=True, exist_ok=True)
    p = d / "forecast.json"
    write_atomic_text(p, json.dumps(report, indent=2))
    return p


def _evaluate_naive_control(cfg, run_id, grid, train_steps, eval_steps):
    """Replay the greedy portfolio policy on the restricted TRAIN and EVAL candidates."""
    from dynamix.naive_core import NAIVE_MODELS

    naive = grid.loc[grid["model"].isin(NAIVE_MODELS)]
    if naive.empty:
        return None
    train = naive.loc[naive.dataset_index.isin(train_steps)]
    evaluation = naive.loc[naive.dataset_index.isin(eval_steps)]
    control = {
        "role": "descriptive_control", "selector": "greedy",
        "candidate_filter": list(NAIVE_MODELS),
        "models_present": sorted(set(train.model) | set(evaluation.model)),
        "train_models": sorted(set(train.model)), "eval_models": sorted(set(evaluation.model)),
        "train_draw_ids": list(train_steps), "eval_draw_ids": list(eval_steps),
        "settings": {**cfg.base_strategy_params(), "max_tickets": cfg.max_tickets_per_draw,
                     "enforce_exact_k": cfg.enforce_exact_k_tickets, "seed": cfg.seed,
                     "baseline_seeds": cfg.baseline_seeds, "ticket_cost_eur": cfg.ticket_cost_eur,
                     "naive_frequency_seed": grid.attrs.get("naive_frequency_seed"),
                     "payout_by_hits": cfg.payout_by_hits},
        "status": "unavailable",
    }
    cells = set(naive[["dataset_index", "ts"]].itertuples(index=False, name=None))
    missing = [{"dataset_index": int(i), "ts": ts} for i in [*train_steps, *eval_steps]
               for ts in cfg.ts_list if (i, ts) not in cells]
    if missing:
        return dict(control, reason="Incomplete naive candidate coverage", missing=missing)
    counts = train.hit.value_counts()
    if min(counts.get(0, 0), counts.get(1, 0)) < 3:
        return dict(control, reason="Restricted TRAIN needs three observations of each hit class for calibration")
    engine, _ = _fit_engine_from_grid(cfg=cfg, run_id=run_id, grid=train, train_steps=train_steps)
    draws = []
    for index in eval_steps:
        step = evaluation.loc[evaluation.dataset_index == index]
        shortlists = engine.build_shortlists_for_step(step, shortlist_m=cfg.shortlist_m)
        pool = engine.build_ticket_pool_beam(shortlists, beam=cfg.beam)
        tickets, _, _ = select_portfolio_greedy(
            cfg, engine, pool, shortlists, max_tickets=cfg.max_tickets_per_draw,
            max_overlap_k=cfg.max_overlap_k, hit_threshold=cfg.hit_threshold,
        )
        truth = tuple(int(step.loc[step.ts == ts, "true"].iloc[0]) for ts in cfg.ts_list)
        economics = compute_portfolio_economics(tickets, truth, payout_by_hits=cfg.payout_by_hits,
                                                ticket_cost_eur=cfg.ticket_cost_eur)
        draws.append({"dataset_index": int(index), "tickets": [list(t) for t in tickets],
                      "hits": [realized_hits(t, truth) for t in tickets], **economics})
    matched = all(len(draw["tickets"]) == cfg.max_tickets_per_draw for draw in draws)
    totals = {key: sum(draw[key] for draw in draws) for key in ("cost_eur", "gross_eur", "net_eur")}
    return dict(control, status="measured", exposure="matched" if matched else "underfilled",
                draws=draws, **totals)


def _run_optimize(cfg) -> None:
    t0 = time.monotonic()
    audit = current_attempt()
    if audit is not None:
        audit.mark_stage("load_grid")
        audit.record["strategies"] = sorted(cfg.which_optimizers())

    rolling = getattr(cfg, "validation", "single-split") == "walk-forward"
    control = getattr(cfg, "control", None) == "permutation"
    if not rolling and not control:
        ensure_dirs(cfg)

    # Resolve grid run id
    t1 = time.monotonic()
    run_id, cfg = _resolve_latest_grid_run_id(cfg)
    log.info(f"[OPT] Grid run id resolved: {run_id} (elapsed={_fmt_hms(time.monotonic() - t1)})")

    # Load grid
    t_load = time.monotonic()
    log.info(f"[OPT] Loading StatGrid: {cfg.exports_dir / run_id}")
    coverage_plan = {}
    grid = load_statgrid_run(cfg, run_id, coverage_plan=coverage_plan)
    if audit is not None:
        audit.record["grid_input"].update(run_id=artifact_id(run_id), rows=len(grid))
        audit.record["grid_rows"] = len(grid)
        audit.record["observed_families"] = model_families(grid["model"].unique())
        audit.record["work_units"] = 0
        audit.mark_stage("plan")
    optimize_slice = partial(_optimize_slice, coverage_plan=coverage_plan or None)
    log.info(
        f"[OPT] Grid loaded: rows={len(grid):,d} cols={len(grid.columns):,d} (elapsed={_fmt_hms(time.monotonic() - t_load)})"
    )

    # Order steps
    t_steps = time.monotonic()
    steps_all = sorted(pd.unique(grid["dataset_index"]).tolist())
    if not steps_all:
        raise ValueError("Grid has no steps (dataset_index unique empty).")
    log.info(
        f"[OPT] Steps discovered: n_steps={len(steps_all):,d} min={int(steps_all[0])} max={int(steps_all[-1])} (elapsed={_fmt_hms(time.monotonic() - t_steps)})"
    )

    if rolling and control:
        raise ValueError("permutation control requires single-split validation")
    if rolling:
        _run_walk_forward(cfg, run_id, grid, steps_all, optimize_slice)
        return

    # Resolve slices
    t_slice = time.monotonic()
    slice_info = resolve_slices(
        steps_all,
        train_frac=cfg.train_frac,
        train_end_step=cfg.train_end_step,
        eval_start_step=cfg.eval_start_step,
        eval_end_step=cfg.eval_end_step,
        slice_mode=getattr(cfg, "slice_mode", "pos"),
    )
    _print_slice_summary(slice_info)
    _print_slice_interpretation(slice_info=slice_info, cfg=cfg, steps_all=[int(x) for x in steps_all])
    log.info(f"[OPT] Slicing elapsed={_fmt_hms(time.monotonic() - t_slice)}")

    if control:
        path = run_permutation(cfg, run_id, grid, slice_info, optimize_slice)
        log.info("[OPT] Permutation report: %s", path)
    else:
        identity = experiment(cfg, run_id, grid, slice_info)["identity"] if cfg.resume == "none" else None
        optimize_slice(cfg, run_id, grid, slice_info, t0, experiment_identity=identity)


def _strategy_result(strategy, execute, cfg, opt_run_id, state, grid, engine, *steps):
    audit = current_attempt()
    previous_count = len(state.get("stages", {}).get(strategy, {}).get("diag_rows", [])) if audit is not None else 0
    result = execute(cfg, opt_run_id, state, grid, engine, *steps)
    if audit is not None:
        audit.record["work_units"] += max(0, len(result.diag_rows) - previous_count)
    return result


def _optimize_slice(cfg, run_id, grid, slice_info, t0, *, grid_fp=None, experiment_identity=None,
                    coverage_plan=None):
    audit = current_attempt()
    if audit is not None:
        audit.mark_stage("load_state")
    train_steps = slice_info["train_steps_dataset_index"]
    eval_steps = slice_info["eval_steps_dataset_index"]
    if not eval_steps:
        raise ValueError("Evaluation slice is empty. Adjust slicing arguments.")
    if not train_steps or max(train_steps) >= min(eval_steps):
        raise ValueError("Evaluation draws must follow a nonempty TRAIN slice. Adjust slicing arguments.")

    eval_truth = evaluation_truth(grid, cfg.ts_list, eval_steps)

    # Fingerprint for resume safety
    log.info("[OPT] Computing grid fingerprint...")
    t_fp = time.monotonic()
    if grid_fp is None:
        grid_fp = compute_grid_fingerprint(grid, cfg.ts_list)
    log.info(
        f"[OPT] Fingerprint computed: n_steps={grid_fp.get('n_steps')} (elapsed={_fmt_hms(time.monotonic() - t_fp)})"
    )

    # Resume or init opt state
    log.info("[OPT] Loading/initializing optimizer state...")
    t_state = time.monotonic()
    opt_run_id, state = load_state_or_init(cfg, run_id, grid_fp, slice_info)
    if audit is not None and getattr(cfg, "validation", None) != "walk-forward":
        audit.record["logical_run_id"] = artifact_id(opt_run_id)
    log.info(
        f"[OPT] opt_run_id={opt_run_id} | resuming={bool(state.get('resuming', False))} (elapsed={_fmt_hms(time.monotonic() - t_state)})"
    )

    # Extra safety validation (redundant but explicit)
    if state.get("resuming", False):
        validate_resume_or_fail(
            loaded_state=state,
            grid_run_id=run_id,
            grid_fingerprint=grid_fp,
            config_identity=cfg.config_identity(),
            slice_info=slice_info,
        )

    if state.get("stages") and state.get("selection_policy") != SELECTION_POLICY:
        raise ValueError("Resume refused: cached scores used a legacy selection policy. "
                         "Start a fresh optimize run with --resume none.")
    state["selection_policy"] = SELECTION_POLICY

    # Ordinary optimizer checkpoints sample truth and may reuse historical scores.
    # Full content equality is required only for attaching this descriptive evidence.
    from dynamix.coverage_map import summary_evidence
    coverage = summary_evidence(grid, grid_fp, slice_info, coverage_plan,
                                getattr(cfg, "validation", None) == "walk-forward")
    if "permutation_arm" not in grid_fp:
        plan_bytes = json.dumps(coverage_plan, sort_keys=True).encode("utf-8")
        coverage_identity = (expanded_grid_digest(grid), hashlib.sha256(plan_bytes).hexdigest())
        if audit is not None:
            audit.record["grid_input"]["sha256"] = coverage_identity[0]
        if state.get("resuming") and state.get("coverage_identity") != coverage_identity:
            coverage = {"coverage_unavailable": "Saved optimizer state has no matching full grid and coverage identity."}
        elif not state.get("resuming"):
            state["coverage_identity"] = coverage_identity

    # Fit engine
    if audit is not None:
        audit.mark_stage("fit")
    rolling = getattr(cfg, "validation", "single-split") == "walk-forward"
    fit_grid = grid.loc[grid["dataset_index"].isin(train_steps)] if rolling else grid
    engine, _truth_tables = _fit_engine_from_grid(cfg=cfg, run_id=run_id, grid=fit_grid, train_steps=train_steps)
    if audit is not None:
        audit.record["work_units"] += engine.fit_info.n_train_rows
        audit.mark_stage("strategies")

    # Save baseline params into state (deterministic)
    state.setdefault("strategy", {})
    state["strategy"]["base_params"] = cfg.base_strategy_params()
    save_state(cfg, opt_run_id, state)
    log.info("[OPT] State checkpoint saved after training.")

    want = sorted(list(cfg.which_optimizers()))
    log.info(f"[OPT] Optimizers selected: {want}")
    non_default = sorted(cfg.non_default_optimizers_selected())
    if non_default:
        log.info(
            f"[OPT] NOTE: opt-in optimizer(s) selected: {non_default}. These are excluded from "
            "`--optimizer all` because they are expensive (e.g. `evo` is a seeded genetic "
            "hyperparameter search over TRAIN)."
        )
    log.info("[OPT] ------------------ Strategy execution begins ------------------")

    t_exec = time.monotonic()

    all_diag_rows: List[Dict[str, Any]] = []
    results: Dict[str, Any] = {}

    if "greedy" in want:
        log.info("[OPT] Running: greedy")
        res = _strategy_result("greedy", run_greedy, cfg, opt_run_id, state, grid, engine, eval_steps)
        results["greedy"] = res.summary
        all_diag_rows.extend(res.diag_rows)
        state = res.state
        save_state(cfg, opt_run_id, state)
        log.info("[OPT] greedy done + checkpoint saved")

    if "milp" in want:
        log.info("[OPT] Running: milp")
        res = _strategy_result("milp", run_milp, cfg, opt_run_id, state, grid, engine, eval_steps)
        results["milp"] = res.summary
        all_diag_rows.extend(res.diag_rows)
        state = res.state
        save_state(cfg, opt_run_id, state)
        log.info("[OPT] milp done + checkpoint saved")

    if "bandit" in want:
        log.info("[OPT] Running: bandit")
        res = _strategy_result("bandit", run_bandit, cfg, opt_run_id, state, grid, engine, eval_steps)
        results["bandit"] = res.summary
        all_diag_rows.extend(res.diag_rows)
        state = res.state
        save_state(cfg, opt_run_id, state)
        log.info("[OPT] bandit done + checkpoint saved")

    if "evo" in want:
        log.info("[OPT] Running: evo")
        res = _strategy_result("evo", run_evolutionary, cfg, opt_run_id, state, grid, engine, eval_steps, train_steps)
        results["evolutionary"] = res.summary
        all_diag_rows.extend(res.diag_rows)
        state = res.state
        save_state(cfg, opt_run_id, state)
        log.info("[OPT] evo done + checkpoint saved")

    log.info(f"[OPT] Strategy execution finished (elapsed={_fmt_hms(time.monotonic() - t_exec)})")

    # Persist diagnostics + calibration reports
    if audit is not None:
        audit.mark_stage("report")
    log.info("[OPT] Writing diagnostics (current + history)...")
    t_rep = time.monotonic()
    diag_df = write_diagnostics_current_and_history(cfg, opt_run_id, run_id, all_diag_rows)

    log.info("[OPT] Writing calibration report (current + history)...")
    calib_df = write_calibration_current_and_history(cfg, opt_run_id, run_id, diag_df)
    log.info(f"[OPT] Reports written (elapsed={_fmt_hms(time.monotonic() - t_rep)})")

    # Generate the original-seed tickets from TRAIN and score on this arm or fold.
    # Pools are drawn from TRAIN truth only (leakage-safe); evaluated over the EVAL draws.
    value_pools = build_value_pools_from_grid(fit_grid, list(cfg.ts_list), steps=train_steps)
    baseline = random_ticket_baseline(
        cfg,
        value_pools,
        seed=int(cfg.seed),
        n_tickets=int(cfg.max_tickets_per_draw),
        eval_truth=eval_truth,
    )

    # Final summary
    log.info("[OPT] Writing final summary...")
    t_sum = time.monotonic()
    include_equity = "permutation_arm" not in grid_fp and "coverage_unavailable" not in coverage
    distribution = baseline_distribution(cfg, value_pools, eval_truth=eval_truth, include_equity=include_equity)
    equity_band = distribution.pop("equity_band", None)
    from opt.opt_seed_check import replay_slice, summarize_seed_check
    replicas = {}
    if getattr(cfg, "seed_check", None) is not None:
        seeds = range(cfg.seed, cfg.seed + cfg.seed_check)
        replicas = replay_slice(cfg, seeds, grid, engine, train_steps, eval_steps, all_diag_rows,
                                state.get("seed"), resumed=bool(state.get("resuming")), baseline=baseline)
    seed_summary = None if rolling else summarize_seed_check(cfg, [(1, len(eval_steps), replicas)])
    naive_control = _evaluate_naive_control(cfg, run_id, grid, train_steps, eval_steps)
    from opt.opt_analytic import analytic_reference
    board = write_final_summary(
        cfg, opt_run_id, run_id, grid_fp, slice_info, results, diag_df, calib_df,
        baseline=baseline, distribution=distribution, control_seed=int(cfg.seed), seed_sensitivity=seed_summary,
        naive_control=naive_control, experiment_identity=experiment_identity,
        analytic_control=analytic_reference(cfg, grid, eval_truth),
        coverage_evidence=coverage, equity_band=equity_band,
    )
    log.info(f"[OPT] Final summary done (elapsed={_fmt_hms(time.monotonic() - t_sum)})")

    _print_scoreboard_verdict(board, cfg)

    log.info("[OPT] Done.")
    log.info(f"[OPT] Results keys: {sorted(list(results.keys()))}")
    log.info(results)
    log.info(f"[OPT] Total elapsed={_fmt_hms(time.monotonic() - t0)}")
    if rolling:
        return {
            "train_draw_ids": sorted(fit_grid["dataset_index"].unique().tolist()),
            "fit_rows": engine.fit_info.n_train_rows,
            "truth_history_ids": _truth_tables.steps_ordered,
            "baseline_pool_rows": sum(map(len, value_pools.values())),
            **({"strategy_seed_observations": replicas} if replicas else {}),
        }


def _run_walk_forward(cfg, run_id, grid, steps_all, optimize_slice):
    from opt.opt_walkforward import publish_walkforward

    plan = plan_walk_forward(steps_all, cfg.fold_train_size, cfg.fold_eval_size)
    grid_fp = compute_grid_fingerprint(grid, cfg.ts_list)
    # Identity of all expanded rows, including order and column names. The normal
    # resume fingerprint intentionally samples only part of the grid.
    digest = expanded_grid_digest(grid)
    invocation = datetime.now().strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex
    audit = current_attempt()
    if audit is not None:
        audit.record["logical_run_id"] = invocation
        audit.record["grid_input"]["sha256"] = digest
    run_root = cfg.opt_dir / "WalkForward" / invocation
    run_root.mkdir(parents=True, exist_ok=False)
    log.info(f"[OPT] Walk-forward artifacts: {run_root}")
    completed = []
    folds = plan["folds"]
    log.info(f"[OPT][walk-forward] progress: 0/{len(folds)}")
    emit_progress("opt-walk-forward", 0, len(folds), logger=log)
    for membership in folds:
        number = membership["fold"]
        fold_dir = run_root / f"fold_{number:04d}"
        diag_dir = fold_dir / "Diagnostics"
        fold_cfg = replace(cfg, opt_dir=fold_dir, state_dir=fold_dir / "State",
                           diag_dir=diag_dir, diag_history_dir=diag_dir / "history",
                           graphs_dir=fold_dir / "Graphs")
        ensure_dirs(fold_cfg)
        provenance = optimize_slice(fold_cfg, run_id, grid, membership, time.monotonic(), grid_fp=grid_fp)
        completed.append((membership, provenance, fold_dir / "summary_current.json"))
        log.info(f"[OPT][walk-forward] progress: {number}/{len(folds)}")
        emit_progress("opt-walk-forward", number, len(folds), logger=log)
    summary = publish_walkforward(cfg, invocation, run_id, digest, plan, completed)
    log.info(f"[OPT] Walk-forward summary: {summary}")


def _run_forecast(cfg) -> None:
    """
    Forecast action:
      - Loads latest StatGrid (or explicit run_id)
      - Fits ConditionalProbEngine on TRAIN slice (no leakage)
      - Builds next-step candidate grid internally (Option B) using Stat.py forecasting
      - Generates up to 5 positional tickets (cfg.max_tickets_per_draw)
      - Writes forecast.json under state_dir/<opt_run_id>/
    """
    if getattr(cfg, "validation", "single-split") == "walk-forward":
        raise ValueError("--validation walk-forward requires --action optimize")
    t0 = time.monotonic()
    ensure_dirs(cfg)

    # Resolve grid run id
    t1 = time.monotonic()
    run_id, cfg = _resolve_latest_grid_run_id(cfg)
    log.info(f"[OPT] Grid run id resolved: {run_id} (elapsed={_fmt_hms(time.monotonic() - t1)})")
    log.info(f"[OPT][forecast] progress: 1/6 (grid resolved) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 1, 6, logger=log)

    # Load grid (needed to fit conditional model and compute truth history)
    t_load = time.monotonic()
    log.info(f"[OPT] Loading StatGrid: {cfg.exports_dir / run_id}")
    grid = load_statgrid_run(cfg, run_id)
    log.info(
        f"[OPT] Grid loaded: rows={len(grid):,d} cols={len(grid.columns):,d} (elapsed={_fmt_hms(time.monotonic() - t_load)})"
    )
    log.info(f"[OPT][forecast] progress: 2/6 (grid loaded) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 2, 6, logger=log)

    # Steps
    steps_all = sorted(pd.unique(grid["dataset_index"]).tolist())
    if not steps_all:
        raise ValueError("Grid has no steps (dataset_index unique empty).")
    log.info(
        f"[OPT] Steps discovered: n_steps={len(steps_all):,d} min={int(steps_all[0])} max={int(steps_all[-1])}"
    )

    # Resolve slices: For forecast, eval slice may be empty; we primarily need TRAIN.
    slice_info = resolve_slices(
        steps_all,
        train_frac=cfg.train_frac,
        train_end_step=cfg.train_end_step,
        eval_start_step=cfg.eval_start_step,
        eval_end_step=cfg.eval_end_step,
        slice_mode=getattr(cfg, "slice_mode", "pos"),
    )
    _print_slice_summary(slice_info)
    _print_slice_interpretation(slice_info=slice_info, cfg=cfg, steps_all=[int(x) for x in steps_all])

    train_steps = slice_info.get("train_steps_dataset_index", []) or []
    if not train_steps:
        raise ValueError("TRAIN slice is empty. Adjust slicing arguments for forecast.")

    # Fingerprint (still useful for state provenance)
    log.info("[OPT] Computing grid fingerprint...")
    grid_fp = compute_grid_fingerprint(grid, cfg.ts_list)

    # State: allow resume/latest so forecast can attach to an existing run folder
    log.info("[OPT] Loading/initializing optimizer state...")
    opt_run_id, state = load_state_or_init(cfg, run_id, grid_fp, slice_info)
    log.info(
        f"[OPT] opt_run_id={opt_run_id} | resuming={bool(state.get('resuming', False))}"
    )

    # load_state_or_init validates forecast attachment before returning the state.

    # Fit engine on TRAIN
    engine, _truth_tables = _fit_engine_from_grid(cfg=cfg, run_id=run_id, grid=grid, train_steps=[int(x) for x in train_steps])
    log.info(f"[OPT][forecast] progress: 3/6 (engine fit) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 3, 6, logger=log)

    # Build next-step candidate grid (Option B) from current DATA.csv
    log.info("[OPT][forecast] Building next-step candidate grid from DATA.csv (Option B)...")
    t_cg = time.monotonic()
    step_df, forecast_dataset_index, n_obs = _build_next_step_candidate_grid_via_stat(cfg=cfg, forecast_horizon=1)
    from dynamix.naive_core import ANALYTIC_MODELS

    next_analytic = sorted(set(step_df["model"]).intersection(ANALYTIC_MODELS))
    if next_analytic != grid_fp.get("analytic_models", []):
        raise ValueError("Forecast refused: analytic models differ between the fitted grid and next-draw candidates.")
    log.info(
        f"[OPT][forecast] Candidate grid built for dataset_index={forecast_dataset_index} (n_obs={n_obs}) "
        f"rows={len(step_df):,d} (elapsed={_fmt_hms(time.monotonic() - t_cg)})"
    )
    log.info(f"[OPT][forecast] progress: 4/6 (candidate grid built) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 4, 6, logger=log)

    # Generate tickets
    log.info("[OPT][forecast] Selecting tickets...")
    t_sel = time.monotonic()
    report = _forecast_tickets(cfg=cfg, engine=engine, step_df=step_df, forecast_dataset_index=forecast_dataset_index)
    log.info(f"[OPT][forecast] Ticket selection done (elapsed={_fmt_hms(time.monotonic() - t_sel)})")
    log.info(f"[OPT][forecast] progress: 5/6 (tickets selected) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 5, 6, logger=log)

    # Attach provenance
    report["grid_run_id"] = str(run_id)
    report["opt_run_id"] = str(opt_run_id)
    report["grid_fingerprint"] = grid_fp
    report["slice_info"] = slice_info
    report["config_identity"] = cfg.config_identity()
    report["base_params"] = cfg.base_strategy_params()
    report["historical_recommendation_status"] = "not_evaluated_forecast"
    log.info("[OPT][forecast] Forecast uses the configured portfolio. Cross-fold evaluation requires optimize.")
    if state.get("resuming") and state.get("stages") and state.get("selection_policy") != SELECTION_POLICY:
        report["attached_backtest_policy"] = "legacy_truth_assisted"
        log.warning("[OPT][forecast] Attached checkpoint contains legacy truth-assisted backtest scores.")

    # Persist report under state dir
    out_path = _write_forecast_report(cfg=cfg, opt_run_id=opt_run_id, report=report)
    log.info(f"[OPT][forecast] progress: 6/6 (report written) | elapsed={_fmt_hms(time.monotonic() - t0)}")
    emit_progress("opt-forecast", 6, 6, logger=log)

    # Also checkpoint state with a note
    state.setdefault("forecast", {})
    state["forecast"]["last_forecast_dataset_index"] = int(forecast_dataset_index)
    state["forecast"]["last_forecast_at"] = datetime.now().isoformat(timespec="seconds")
    state["forecast"]["forecast_report_path"] = str(out_path)
    save_state(cfg, opt_run_id, state)

    # Console output (operator-friendly)
    log.info("[OPT][forecast] -------------------------------------------------------------")
    log.info(f"[OPT][forecast] NEXT STEP dataset_index={forecast_dataset_index}")
    log.info(f"[OPT][forecast] tickets_count={report['tickets_count']} max_tickets={report['max_tickets']}")
    log.info(f"[OPT][forecast] tickets: {report['tickets_str']}")
    log.info(f"[OPT][forecast] q_any={report['q_any']:.6f} | q_per_ticket={report['q_per_ticket_str']}")
    log.info(f"[OPT][forecast] report_path={out_path}")
    log.info("[OPT][forecast] -------------------------------------------------------------")
    log.info(f"[OPT] Total elapsed={_fmt_hms(time.monotonic() - t0)}")


def _dispatch(args) -> None:
    cfg = build_config(args)

    _setup_opt_logging(bool(getattr(cfg, "quiet", False)))
    audit = current_attempt()
    if audit is not None:
        audit.observe_warnings(logging.getLogger(), log)
    _print_header(cfg)

    action = str(getattr(cfg, "action", "optimize") or "optimize").strip().lower()
    if action not in {"optimize", "forecast"}:
        raise ValueError("--action must be one of: optimize, forecast")

    if action == "forecast":
        _run_forecast(cfg)
    else:
        _run_optimize(cfg)


def main() -> None:
    args = parse_args()
    if args.action == "forecast":
        _dispatch(args)
        return
    arguments = dict(resume=args.resume != "none", optimizer=args.optimizer, validation=args.validation,
                     control=args.control, max_tickets=args.max_tickets, fold_train_size=args.fold_train_size,
                     fold_eval_size=args.fold_eval_size, seed_check=args.seed_check)
    with audit_attempt("optimize", arguments, interrupt_exit=130):
        _dispatch(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("\n[OPT] Interrupted.")
        sys.exit(130)
