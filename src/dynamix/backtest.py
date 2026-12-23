"""Rolling-origin backtest and per-step scorekeeping."""

from __future__ import annotations

import logging
import math
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set
from uuid import uuid4

import pandas as pd

from .candidate_grid import RoundingMode, WorkerError, _format_step_label, apply_round
from .lottery_rules import validate_truth_value
from .naive_core import LEGACY_MODELS, naive_seed
from .progress import emit_progress
from .range_diagnostics import new_range_summary, observe_step
from .run_audit import Attempt, current_attempt, model_families

# Mutable configuration and legacy patch points live in the public stat facade.


Stats = Dict[RoundingMode, Dict[str, Dict[str, int]]]


MultiHitCounts = Dict[str, int]


HitDistribution = Dict[RoundingMode, Dict[str, Dict[int, int]]]


OverlayDistribution = Dict[int, int]


OverlayWitness = Dict[str, Any]


def init_stats() -> Stats:
    from . import stat as runtime

    stats: Stats = {}
    for mode in RoundingMode:
        stats[mode] = {}
        for model in runtime.MODEL_NAMES:
            stats[mode][model] = {ts: 0 for ts in runtime.TS_LIST}
    return stats


def init_multi_hit_counts() -> MultiHitCounts:
    from . import stat as runtime

    return {model: 0 for model in runtime.MODEL_NAMES}


def init_hit_distribution() -> HitDistribution:
    from . import stat as runtime

    max_hits = len(runtime.TS_LIST)
    dist: HitDistribution = {}
    for mode in RoundingMode:
        dist[mode] = {}
        for model in runtime.MODEL_NAMES:
            dist[mode][model] = {h: 0 for h in range(0, max_hits + 1)}
    return dist


def init_error_counts() -> Dict[str, int]:
    return {"total": 0}


def _slice_history(ts_df: pd.DataFrame, end_idx: int, window_rounds: int) -> pd.DataFrame:
    if window_rounds <= 0:
        return ts_df.iloc[:end_idx]
    start = max(0, int(end_idx) - int(window_rounds))
    return ts_df.iloc[start:end_idx]


def _matching_roundings(prediction: float, truth: int) -> tuple[RoundingMode, ...]:
    """Keep the modes that match the observed value in their canonical order."""
    return tuple(mode for mode in RoundingMode if apply_round(prediction, mode) == truth)


def update_stats_for_step(
    stats: Stats,
    multi_hit_counts: MultiHitCounts,
    hit_distribution: HitDistribution,
    overlay_distribution: OverlayDistribution,
    true_row: pd.Series,
    model_forecasts: Dict[str, Dict[str, float]],
    *,
    dataset_index: int,
    step_date: Any,
    overlay_witnesses: Optional[List[OverlayWitness]] = None,
    multi_hit_threshold: int = 3,
) -> None:
    from . import stat as runtime

    union_correct_hits: Set[str] = set()

    for model_name, forecast_map in model_forecasts.items():
        if model_name not in runtime.MODEL_NAMES or not forecast_map:
            continue

        matches_for_rounding: Dict[RoundingMode, int] = {m: 0 for m in RoundingMode}

        for ts_name in runtime.TS_LIST:
            if ts_name not in forecast_map:
                continue
            if ts_name not in true_row.index:
                raise ValueError(f"Invalid truth: missing column '{ts_name}'")
            true_val = validate_truth_value(true_row[ts_name], ts_name)
            try:
                pred_val = float(forecast_map[ts_name])
            except Exception:  # noqa: BLE001
                continue
            if not math.isfinite(pred_val):
                runtime.log.warning("Skipping non-finite stats prediction ts=%s model=%s", ts_name, model_name)
                continue

            for mode in _matching_roundings(pred_val, true_val):
                stats[mode][model_name][ts_name] += 1
                matches_for_rounding[mode] += 1
                union_correct_hits.add(ts_name)

        for mode, hits in matches_for_rounding.items():
            if 0 <= hits <= len(runtime.TS_LIST):
                hit_distribution[mode][model_name][hits] += 1

        if max(matches_for_rounding.values()) >= int(multi_hit_threshold):
            multi_hit_counts[model_name] += 1

    overlay_hits = len(union_correct_hits)
    if 0 <= overlay_hits <= len(runtime.TS_LIST):
        overlay_distribution[overlay_hits] += 1

    if (
        runtime.STATS_RECORD_OVERLAY_WITNESSES
        and overlay_witnesses is not None
        and overlay_hits >= runtime.STATS_OVERLAY_MIN_HITS_TO_RECORD
    ):
        oh, per_ts = runtime.build_overlay_witness_for_step(true_row, model_forecasts)

        if oh != overlay_hits:
            runtime.log.warning(
                "Overlay witness hit count mismatch at index=%d: union=%d witness=%d",
                dataset_index,
                overlay_hits,
                oh,
            )
            overlay_hits = oh

        step_label = _format_step_label(int(dataset_index), step_date)
        try:
            date_str = step_date.isoformat() if hasattr(step_date, "isoformat") else str(step_date)
        except Exception:
            date_str = str(step_date)

        overlay_witnesses.append(
            {
                "dataset_index": int(dataset_index),
                "step_label": str(step_label),
                "date": date_str,
                "overlay_hits": int(overlay_hits),
                "per_ts": per_ts,
            }
        )


def _log_worker_errors(
    errors: List[WorkerError],
    *,
    state: Dict[str, Any],
    dataset_index: int,
    step_num: int,
) -> None:
    from . import stat as runtime

    if not errors:
        return

    for e in errors:
        model = str(e.get("model", "UNKNOWN"))
        ts = str(e.get("ts", "UNKNOWN"))
        msg = str(e.get("error", ""))
        hist = e.get("history_len", "?")
        runtime.log.error(
            "Worker error at step=%d index=%d ts=%s model=%s history_len=%s error=%s",
            step_num,
            dataset_index,
            ts,
            model,
            hist,
            msg,
        )
        tb = e.get("traceback")
        if tb:
            runtime.log.error("Traceback (trimmed):\n%s", tb)

        ec = state.setdefault("error_counts", init_error_counts())
        ec["total"] = int(ec.get("total", 0)) + 1
        ec[model] = int(ec.get(model, 0)) + 1
        if e.get("kind") == "non_finite_prediction":
            ec["non_finite_predictions"] = int(ec.get("non_finite_predictions", 0)) + 1

        if runtime.STATS_STORE_RECENT_ERRORS:
            recent = state.setdefault("recent_errors", [])
            if isinstance(recent, list):
                recent.append(
                    {
                        "step": int(step_num),
                        "dataset_index": int(dataset_index),
                        "ts": ts,
                        "model": model,
                        "error": msg,
                    }
                )
                cap = max(0, runtime.STATS_RECENT_ERRORS_CAP)
                if cap > 0 and len(recent) > cap:
                    del recent[:-cap]


def _select_resume_checkpoint(resume_arg: str | None, stats_dir: Path) -> tuple[Path | None, str]:
    from . import stat as runtime

    cp_path: Optional[Path] = None
    if resume_arg == "latest":
        cp_path = runtime.find_latest_checkpoint(stats_dir)
    elif resume_arg:
        if Path(resume_arg).exists():
            cp_path = Path(resume_arg)
        elif resume_arg.isdigit():
            step = int(resume_arg)
            cp_path = runtime.find_latest_checkpoint(stats_dir, step=step) or runtime.checkpoint_path(stats_dir, step)
        else:
            raise FileNotFoundError(f"Checkpoint spec not found: {resume_arg}")
    checkpoint_run_id = uuid4().hex
    if cp_path is not None:
        cp_path = runtime.validate_local_checkpoint_path(cp_path, stats_dir)
        runtime.log.info("Selected backtest checkpoint: %s", cp_path)
        # A numbered legacy save can be resumed into a new namespace without overwriting it.
        prior_run_id = cp_path.stem.removeprefix(runtime.CHECKPOINT_PREFIX).partition("_")[2]
        checkpoint_run_id = prior_run_id or checkpoint_run_id

    return cp_path, checkpoint_run_id


def _restore_resume_state(
    cp_path: Path, ts_df: pd.DataFrame, state: dict[str, Any], identity: dict[str, Any],
    effective_window: int,
) -> None:
    from . import stat as runtime

    saved = runtime.load_checkpoint(cp_path)
    if not isinstance(saved, dict) or type(saved.get("last_step")) is not int:
        raise runtime.ResumeHistoryError("the checkpoint does not record verifiable draw history for every saved step",
                                 checkpoint=cp_path.name)
    legacy_identity = {"models": list(LEGACY_MODELS), "warmup": runtime.C.STATS_MIN_HISTORY,
                       "frequency_seed": None}
    if saved.get("forecast_identity", legacy_identity) != identity:
        raise ValueError("Checkpoint model selection, seed or warmup differs. Start a fresh run.")
    try:
        runtime.validate_resume_history(ts_df, saved.get("training_segments"), runtime.MIN_STAT_HISTORY, saved["last_step"])
    except runtime.ResumeHistoryError as exc:
        raise runtime.ResumeHistoryError(exc.reason, checkpoint=cp_path.name) from exc
    runtime.log.info("Resuming from checkpoint: %s", cp_path)
    state.update(saved)

    state.setdefault("overlay_witnesses", [])
    state.setdefault("error_counts", init_error_counts())
    state.setdefault("recent_errors", [])
    cp_window = int(state.get("training_window_rounds", 0) or 0)

    if "training_window_rounds" not in saved:
        runtime.log.warning(
            "Legacy checkpoint detected (no training_window_rounds stored). "
            "Assuming checkpoint window=0 (full history) for provenance."
        )

    if cp_window != int(effective_window):
        runtime.log.warning(
            "Training window differs between checkpoint and current run: "
            "checkpoint=%d, current_effective=%d. "
            "Resume is allowed, but results will be a mixed-regime run.",
            cp_window,
            int(effective_window),
        )

    # Always store current run's effective window for provenance going forward.
    state["training_window_rounds"] = int(effective_window)


def _checkpoint_export_fields(
    export_mode: str, run_id: str, root: Path, exporting: bool,
) -> dict[str, str]:
    """Describe the export associated with a checkpoint without reading or writing it."""
    return {
        "export_mode": str(export_mode),
        "export_run_id": str(run_id),
        "export_dir": str(root / run_id) if exporting else "",
    }


def _count_forecasting_models(model_names: Sequence[str], forecasts: dict[str, dict[str, float]]) -> int:
    """Count models with usable per-position maps from a complete collection."""
    return sum(1 for model in model_names if isinstance(forecasts[model], dict) and forecasts[model])


def _observed_model_names(forecasts: dict[str, dict[str, float]]) -> list[str]:
    return [model for model, values in forecasts.items() if isinstance(values, dict) and values]


def _audit_input(audit: Attempt | None, frame: pd.DataFrame) -> None:
    if audit is not None:
        audit.record["draw_input"].update(rows=len(frame), columns=frame.shape[1])
        audit.mark_stage("validate_history")


def _audit_step(audit: Attempt | None, forecasts: dict[str, dict[str, float]]) -> None:
    if audit is not None:
        audit.record["work_units"] += 1
        observed = model_families(_observed_model_names(forecasts))
        audit.record["observed_families"] = sorted(set(audit.record["observed_families"]).union(observed))


def _audit_stage(audit: Attempt | None, name: str, **fields: Any) -> None:
    if audit is not None:
        audit.record.update(fields)
        audit.mark_stage(name)


def _audit_failure(audit: Attempt | None, name: str, exc: BaseException | None = None) -> None:
    if audit is not None:
        audit.fail(name, exc)


def _audit_setup(audit: Attempt | None, models: Sequence[str]) -> None:
    if audit is not None:
        audit.observe_warnings(logging.getLogger())
        audit.record["selected_families"] = model_families(models)


def _backtest_progress(
    step: int, total: int, index: int, elapsed: float, every: int, fmt_hms: Callable[[float], str],
    *, first_in_session: bool,
) -> tuple[str | None, float] | None:
    """Describe the step about to run, including the first resumed step off cadence."""
    scheduled = step == 1 or step % every == 0
    if not scheduled and not first_in_session:
        return None
    eta = (elapsed / max(step, 1)) * (total - step)
    message = None
    if scheduled:
        pct = (step / total) * 100.0
        message = (
            f"[STAT] progress: {step}/{total} (dataset index={index}, {pct:5.1f}%) | "
            f"elapsed={fmt_hms(elapsed)} | eta={fmt_hms(eta)}"
        )
    return message, max(0.0, eta)


def _emit_backtest_progress(
    logger: logging.Logger, progress: tuple[str | None, float], step: int, total: int,
) -> None:
    message, eta = progress
    if message is not None:
        logger.info(message)
    emit_progress("stat", step, total, eta, logger=logger)


def run_statistics(resume_arg: Optional[str], export_mode: str, dedupe: bool = False) -> None:
    from . import stat as runtime

    audit = current_attempt()
    _build = runtime.build_candidate_grid_rows_deduped if dedupe else runtime.build_candidate_grid_rows
    runtime.DU.ensure_output_dirs()
    logs_dir: Path = Path(getattr(runtime.C, "OUTPUT_LOGS_DIR", Path("Output") / "Logs"))
    log_path = runtime._setup_stat_logging(logs_dir)
    _audit_setup(audit, runtime.MODEL_NAMES)

    stats_dir = runtime.DEFAULT_STATS_DIR
    stats_dir.mkdir(parents=True, exist_ok=True)

    effective_window, window_notes = runtime._resolve_effective_training_window()

    export_mode = runtime._export_mode_normalize(export_mode)

    export_enabled = runtime.STATS_EXPORT_GRID_DEFAULT and (export_mode != "none")

    cp_path, checkpoint_run_id = _select_resume_checkpoint(resume_arg, stats_dir)
    _audit_stage(audit, "load_input", logical_run_id=checkpoint_run_id)

    runtime.log.info("Darts support: HAS_DARTS_CORE=%s, DARTS_ENABLED=%s", runtime.HAS_DARTS_CORE, getattr(runtime.C, "DARTS_ENABLED", True))
    runtime.log.info(
        "Model enables: STATS_ENABLE_DYNAMIX=%s STATS_ENABLE_PCE=%s STATS_ENABLE_DARTS=%s",
        getattr(runtime.C, "STATS_ENABLE_DYNAMIX", True),
        getattr(runtime.C, "STATS_ENABLE_PCE", True),
        getattr(runtime.C, "STATS_ENABLE_DARTS", True),
    )
    runtime.log.info(
        "Training window requested=%d, effective=%d, enforce_min=%s, max_rounds=%d",
        runtime.TRAINING_WINDOW_ROUNDS,
        effective_window,
        runtime.TRAINING_WINDOW_ENFORCE_MIN,
        runtime.TRAINING_WINDOW_MAX_ROUNDS,
    )
    for n in window_notes:
        runtime.log.info("Training window note: %s", n)

    runtime.log.info(
        "Overlay witnesses: enabled=%s, min_hits=%d, store_all_hits=%s, cap_per_ts=%s",
        runtime.STATS_RECORD_OVERLAY_WITNESSES,
        runtime.STATS_OVERLAY_MIN_HITS_TO_RECORD,
        runtime.STATS_OVERLAY_STORE_ALL_HITS,
        ("unlimited" if runtime.STATS_OVERLAY_MAX_CANDIDATES_PER_TS <= 0 else runtime.STATS_OVERLAY_MAX_CANDIDATES_PER_TS),
    )
    runtime.log.info(
        "Error capture: store_recent=%s, recent_cap=%d (checkpointed)",
        runtime.STATS_STORE_RECENT_ERRORS,
        runtime.STATS_RECENT_ERRORS_CAP,
    )
    runtime.log.info(
        "Stat settings: workers=%d, checkpoint_every=%d, progress_every=%d",
        runtime.STATS_MAX_WORKERS,
        runtime.CHECKPOINT_EVERY_STEPS,
        runtime.STATS_PROGRESS_EVERY_STEPS,
    )
    runtime.log.info("Log file: %s", log_path)

    try:
        # A truncated but readable CSV must reach the resume check even below the usual minimum.
        _ts_array, _date_index, ts_df = runtime.DU.load_lottery_data(
            min_history=0 if cp_path is not None else None, record_input_digest=True,
        )
    except Exception as e:  # noqa: BLE001
        if cp_path is not None:
            raise runtime.ResumeHistoryError("the current draw history could not be read", checkpoint=cp_path.name) from e
        if "DynaMix" not in runtime.MODEL_NAMES:
            raise
        _audit_failure(audit, "input_load", e)
        runtime.log.exception("Data load failed: %r", e)
        return

    try:
        ts_df = ts_df.sort_index()
    except Exception:
        pass

    n_obs = ts_df.shape[0]
    _audit_input(audit, ts_df)
    total_steps = n_obs - runtime.MIN_STAT_HISTORY
    runtime.log.info(
        f"[STAT] Dataset observations: {n_obs} (min history={runtime.MIN_STAT_HISTORY}). "
        f"Total forecast steps (tests) possible: {total_steps}."
    )

    if effective_window <= 0:
        runtime.log.info("[STAT] Training window: DISABLED (full history).")
    else:
        runtime.log.info(f"[STAT] Training window: last {effective_window} rounds.")

    identity = {"models": runtime.MODEL_NAMES, "warmup": runtime.MIN_STAT_HISTORY,
                "frequency_seed": naive_seed() if "naive-freq" in runtime.MODEL_NAMES else None}
    state: Dict[str, Any] = {
        "forecast_identity": identity,
        "last_step": runtime.MIN_STAT_HISTORY - 1,
        "stats": init_stats(),
        "multi_hit": init_multi_hit_counts(),
        "hit_dist": init_hit_distribution(),
        "overlay_dist": runtime.init_overlay_distribution(),
        "start_time_offset": 0.0,
        "overlay_witnesses": [],
        "error_counts": init_error_counts(),
        "recent_errors": [],
        "training_window_rounds": int(effective_window),
    }

    if cp_path is not None:
        _restore_resume_state(cp_path, ts_df, state, identity, effective_window)

    if n_obs <= runtime.MIN_STAT_HISTORY:
        if "DynaMix" not in runtime.MODEL_NAMES:
            raise ValueError(f"Need more than {runtime.MIN_STAT_HISTORY} draws for this warmup")
        _audit_failure(audit, "insufficient_history")
        runtime.log.error("Insufficient data for statistics: n_obs=%d min_history=%d", n_obs, runtime.MIN_STAT_HISTORY)
        return

    start_idx = int(state["last_step"]) + 1
    segments = state.setdefault("training_segments", [])
    if start_idx == runtime.MIN_STAT_HISTORY:
        # A verified zero-step checkpoint has no prior results to carry into the new segment.
        segments.clear()
    segment = runtime.training_segment(ts_df, segments, start_idx)
    if not segments:
        segments.append(segment)
    # Create export directories and open the exporter only after validating any saved history.
    runtime.OUTPUT_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    runtime.EXPORT_ROOT_DIR.mkdir(parents=True, exist_ok=True)
    export_run_id = runtime._make_export_run_id(export_mode if export_enabled else "none")
    exporter: Optional[runtime.CandidateGridExporter] = None
    if export_enabled:
        try:
            exporter = runtime.CandidateGridExporter(
                runtime.EXPORT_ROOT_DIR, export_run_id, runtime.STATS_EXPORT_FLUSH_EVERY_STEPS, dedupe=dedupe
            )
        except Exception as e:  # noqa: BLE001
            runtime.log.exception("[STAT-EXPORT] Failed to initialize exporter. Export disabled. err=%r", e)
    if exporter is not None:
        runtime.log.info(f"[STAT] Export grid: ENABLED (mode={export_mode}) -> {exporter.export_dir}")
    else:
        runtime.log.info(f"[STAT] Export grid: DISABLED (mode={export_mode})")
    # Legacy checkpoints contain no raw observations. Their covered steps
    # cannot be reconstructed from deduplicated or clamped candidate rows.
    state.setdefault("prediction_ranges", new_range_summary(runtime.MODEL_NAMES, runtime.TS_LIST, start_idx))
    _audit_stage(audit, "backtest", work_units=0, grid_rows=0, observed_families=[])
    if start_idx >= n_obs:
        runtime.log.info("All steps already completed. Printing existing results.")
        runtime.print_results(
            state["stats"],
            state["hit_dist"],
            state["multi_hit"],
            state["overlay_dist"],
            float(state.get("elapsed_total", 0.0)),
        )
        ow = state.get("overlay_witnesses", [])
        if isinstance(ow, list) and ow:
            runtime.print_overlay_witness_report(ow, max_per_hit=None, show_multihit=False)
        return

    runtime.log.info(
        f"[STAT] Starting/Resuming backtest from dataset index {start_idx}. "
        "Independent Variable Mode: ACTIVE. Parallel per-series execution enabled."
    )
    runtime.log.info("Starting from dataset index=%d (last_step=%d)", start_idx, int(state.get("last_step", -1)))

    t0 = time.time()
    multi_hit_threshold = int(getattr(runtime.C, "STATS_MULTI_HIT_THRESHOLD", 3) or 3)

    try:
        with runtime.ProcessPoolExecutor(max_workers=runtime.STATS_MAX_WORKERS) as executor:
            # If export_mode == "full", rebuild export for the checkpoint-covered portion first.
            if export_mode == "full" and exporter is not None:
                export_end = max(runtime.MIN_STAT_HISTORY - 1, start_idx - 1)
                if export_end >= runtime.MIN_STAT_HISTORY:
                    runtime.log.info(
                        "[STAT-EXPORT] FULL mode: rebuilding export for checkpoint coverage. "
                        "export_end_index_inclusive=%d (start_idx=%d).",
                        export_end,
                        start_idx,
                    )
                    _audit_stage(audit, "export_replay")
                    runtime.rebuild_full_export_from_checkpoint_coverage(
                        ts_df=ts_df,
                        executor=executor,
                        exporter=exporter,
                        export_run_id=export_run_id,
                        export_mode="full",
                        effective_window=effective_window,
                        export_end_index_inclusive=export_end,
                        dedupe=dedupe,
                    )
                    _audit_stage(audit, "backtest")
                else:
                    runtime.log.info("[STAT-EXPORT] FULL mode: no checkpoint coverage to rebuild (start is at MIN_STAT_HISTORY).")

            # Main Stat loop: only new steps beyond last_step.
            for i in range(start_idx, n_obs):
                step_wall_t0 = time.perf_counter()

                step_num = i - runtime.MIN_STAT_HISTORY + 1
                elapsed_session = time.time() - t0
                elapsed_total = float(state.get("start_time_offset", 0.0)) + elapsed_session
                progress = _backtest_progress(
                    step_num, total_steps, i, elapsed_total, runtime.STATS_PROGRESS_EVERY_STEPS,
                    runtime._fmt_hms, first_in_session=i == start_idx,
                )
                if progress is not None:
                    _emit_backtest_progress(runtime.log, progress, step_num, total_steps)

                history_df = _slice_history(ts_df, end_idx=i, window_rounds=effective_window)
                true_row = ts_df.iloc[i]
                try:
                    step_date = ts_df.index[i]
                except Exception:
                    step_date = "N/A"

                forecasts, worker_errors = runtime.collect_model_forecasts_for_step(
                    history_df=history_df,
                    executor=executor,
                    forecast_horizon=int(getattr(runtime.C, "FH", 1)),
                )

                _log_worker_errors(worker_errors, state=state, dataset_index=i, step_num=step_num)

                # The collector returns one finite raw prediction per model/TS.
                # Export-only replays use a separate loop and never extend run coverage.
                next_ranges = observe_step(state["prediction_ranges"], forecasts)

                # Export (incremental export of new steps; full mode also exports new steps)
                if exporter is not None:
                    try:
                        rows = _build(
                            run_id=export_run_id,
                            export_mode=export_mode,
                            model_forecasts=forecasts,
                            true_row=true_row,
                            dataset_index=i,
                            step_num=step_num,
                            step_date=step_date,
                            effective_window=effective_window,
                        )
                        exporter.add_rows(rows)
                        exporter.observe_event(i, worker_errors)
                        exporter.step_completed()
                    except Exception as e:  # noqa: BLE001
                        runtime.log.exception("[STAT-EXPORT] Failed to add/flush step=%d idx=%d err=%r", step_num, i, e)

                update_stats_for_step(
                    stats=state["stats"],
                    multi_hit_counts=state["multi_hit"],
                    hit_distribution=state["hit_dist"],
                    overlay_distribution=state["overlay_dist"],
                    true_row=true_row,
                    model_forecasts=forecasts,
                    dataset_index=i,
                    step_date=step_date,
                    overlay_witnesses=state.get("overlay_witnesses", None),
                    multi_hit_threshold=multi_hit_threshold,
                )

                state.update(last_step=i, prediction_ranges=next_ranges)
                _audit_step(audit, forecasts)
                if segments[-1] is not segment:
                    segments.append(segment)
                segment["last_step"] = i

                step_dt = time.perf_counter() - step_wall_t0
                ok_models = _count_forecasting_models(runtime.MODEL_NAMES, forecasts)
                runtime.log.info(
                    "Step done: step=%d/%d index=%d dt=%.3fs ok_models=%d worker_errors=%d overlay_sum=%d history_len=%d",
                    step_num,
                    total_steps,
                    i,
                    step_dt,
                    ok_models,
                    len(worker_errors),
                    int(sum(state["overlay_dist"].values())),
                    int(len(history_df)),
                )

                if step_num % runtime.CHECKPOINT_EVERY_STEPS == 0:
                    payload = dict(state)
                    payload["elapsed_total"] = elapsed_total
                    payload["start_time_offset"] = elapsed_total
                    payload["training_window_rounds"] = int(effective_window)

                    payload.update(_checkpoint_export_fields(
                        export_mode, export_run_id, runtime.EXPORT_ROOT_DIR, exporter is not None,
                    ))

                    if not runtime.STATS_STORE_RECENT_ERRORS:
                        payload["recent_errors"] = []

                    runtime.save_checkpoint(stats_dir, i, payload, run_id=checkpoint_run_id)

    except KeyboardInterrupt as exc:
        _audit_failure(audit, "interrupted", exc)
        print("\n[STAT] KeyboardInterrupt detected. Saving checkpoint and exiting...")
        elapsed_total = float(state.get("start_time_offset", 0.0)) + (time.time() - t0)
        state["elapsed_total"] = elapsed_total
        state["start_time_offset"] = elapsed_total
        state["training_window_rounds"] = int(effective_window)
        state.update(_checkpoint_export_fields(
            export_mode, export_run_id, runtime.EXPORT_ROOT_DIR, exporter is not None,
        ))
        last_step = int(state.get("last_step", runtime.MIN_STAT_HISTORY - 1))
        runtime.save_checkpoint(stats_dir, last_step, state, run_id=checkpoint_run_id)
        if exporter is not None:
            try:
                exporter.flush()
            except Exception:
                pass
        return
    except Exception as e:  # noqa: BLE001
        runtime.log.exception("Fatal error in Stat loop: %r", e)
        elapsed_total = float(state.get("start_time_offset", 0.0)) + (time.time() - t0)
        state["elapsed_total"] = elapsed_total
        state["start_time_offset"] = elapsed_total
        state["training_window_rounds"] = int(effective_window)
        state.update(_checkpoint_export_fields(
            export_mode, export_run_id, runtime.EXPORT_ROOT_DIR, exporter is not None,
        ))
        last_step = int(state.get("last_step", runtime.MIN_STAT_HISTORY - 1))
        runtime.save_checkpoint(stats_dir, last_step, state, run_id=checkpoint_run_id)
        if exporter is not None:
            try:
                exporter.flush()
            except Exception:
                pass
        raise
    finally:
        if exporter is not None:
            try:
                exporter.flush()
            except Exception:
                pass

    _audit_stage(audit, "report")
    final_time = float(state.get("start_time_offset", 0.0)) + (time.time() - t0)
    if exporter is not None and exporter.completed_events and segments:
        try:
            exporter.publish_coverage(segments)
        except OSError as exc:
            runtime.log.warning("Coverage evidence could not be saved: %s", exc)
    state["elapsed_total"] = final_time
    state["training_window_rounds"] = int(effective_window)
    state.update(_checkpoint_export_fields(
        export_mode, export_run_id, runtime.EXPORT_ROOT_DIR, exporter is not None,
    ))

    runtime.print_results(
        state["stats"],
        state["hit_dist"],
        state["multi_hit"],
        state["overlay_dist"],
        final_time,
    )

    ow = state.get("overlay_witnesses", [])
    if isinstance(ow, list) and ow:
        runtime.print_overlay_witness_report(ow, max_per_hit=None, show_multihit=False)

    try:
        payload = dict(state)
        payload["start_time_offset"] = float(state.get("elapsed_total", final_time))
        payload["training_window_rounds"] = int(effective_window)
        runtime.save_checkpoint(stats_dir, int(state.get("last_step", n_obs - 1)), payload, run_id=checkpoint_run_id)
    except Exception:  # noqa: BLE001
        runtime.log.exception("Final checkpoint save failed.")
