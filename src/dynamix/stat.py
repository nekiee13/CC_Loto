"""Compatibility facade and CLI for the rolling statistical backtest."""

from __future__ import annotations

import argparse
import logging
import os
import pickle
import re
import sys
from concurrent.futures import ProcessPoolExecutor as ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, List, Optional, Tuple


if __name__ == "__main__":
    # Run the canonical package module when invoked with python -m dynamix.stat.
    from dynamix.stat import main as package_main

    raise SystemExit(package_main())


# Windows spawn re-executes the launching module as __mp_main__. Workers import
# the grid function directly, so they do not need a second facade namespace.
if __name__ != "__mp_main__":
    # ----------------------------------------------------------------------
    # Project imports (package module: src/dynamix/stat.py -> import as dynamix.stat)
    # ----------------------------------------------------------------------
    from dynamix import constants as C  # type: ignore  # noqa: E402
    from dynamix import data_utils as DU  # type: ignore  # noqa: E402, F401
    from dynamix.atomic_output import temporary_replacement
    from dynamix.run_audit import audit_attempt
    from dynamix.coverage_map import (
        ResumeHistoryError,
        training_segment as training_segment,
        validate_resume_history as validate_resume_history,
    )
    from dynamix.naive_core import naive_seed as naive_seed

    # Forecast collection + candidate-grid construction (extracted to dynamix.candidate_grid in E4).
    # Re-imported here so dynamix.stat keeps exposing these names for backward compatibility.
    from dynamix.candidate_grid import (  # type: ignore  # noqa: E402
        DartCore as DartCore,
        HAS_DARTS_CORE,
        TS_LIST as TS_LIST,
        MODEL_NAMES,
        DARTS_MODEL_TYPES as DARTS_MODEL_TYPES,
        WorkerError as WorkerError,
        ExportRow as ExportRow,
        RoundingMode,
        ROUNDING_MODE_LABELS as ROUNDING_MODE_LABELS,
        rounding_mode_id as rounding_mode_id,
        apply_round as apply_round,
        _is_event_mode as _is_event_mode,
        _format_step_label as _format_step_label,
        _forecast_single_series as _forecast_single_series,
        collect_model_forecasts_for_step as collect_model_forecasts_for_step,
        build_candidate_grid_rows as build_candidate_grid_rows,
        build_candidate_grid_rows_deduped as build_candidate_grid_rows_deduped,
    )


    from .backtest import (
        Stats as Stats,
        MultiHitCounts as MultiHitCounts,
        HitDistribution as HitDistribution,
        OverlayDistribution as OverlayDistribution,
        OverlayWitness as OverlayWitness,
        init_stats as init_stats,
        init_multi_hit_counts as init_multi_hit_counts,
        init_hit_distribution as init_hit_distribution,
        init_error_counts as init_error_counts,
        _slice_history as _slice_history,
        update_stats_for_step as update_stats_for_step,
        _log_worker_errors as _log_worker_errors,
        run_statistics as run_statistics,
    )
    from .overlay_report import (
        init_overlay_distribution as init_overlay_distribution,
        _model_rank as _model_rank,
        _finalize_candidates as _finalize_candidates,
        build_overlay_witness_for_step as build_overlay_witness_for_step,
        print_results as print_results,
        _print_rounding_legend as _print_rounding_legend,
        print_overlay_witness_report as print_overlay_witness_report,
    )
    from .statgrid_export import (
        EXPORT_MODE_VALUES as EXPORT_MODE_VALUES,
        _export_mode_normalize as _export_mode_normalize,
        _make_export_run_id as _make_export_run_id,
        CandidateGridExporter as CandidateGridExporter,
        rebuild_full_export_from_checkpoint_coverage as rebuild_full_export_from_checkpoint_coverage,
    )


    # ----------------------------------------------------------------------
    # Configuration
    # ----------------------------------------------------------------------
    MIN_STAT_HISTORY: int = int(getattr(C, "STATS_MIN_HISTORY", 50))

    STATS_PROGRESS_EVERY_STEPS: int = int(getattr(C, "STATS_PROGRESS_EVERY_STEPS", 1))
    DEFAULT_STATS_DIR: Path = Path(getattr(C, "OUTPUT_DIR", Path("Output"))) / "Stats"
    CHECKPOINT_PREFIX = "stats_checkpoint_step_"
    CHECKPOINT_SUFFIX = ".pkl"
    _CHECKPOINT_NAME = re.compile(r"stats_checkpoint_step_([0-9]+)(?:_([0-9a-f]{32}))?\.pkl")
    CHECKPOINT_EVERY_STEPS: int = int(getattr(C, "STATS_CHECKPOINT_EVERY_STEPS", 10))

    # Max workers for ProcessPool (defaults to CPU count - 1, min 1)
    try:
        _DEFAULT_MAX_WORKERS = max(1, (os.cpu_count() or 2) - 1)
    except Exception:  # pragma: no cover
        _DEFAULT_MAX_WORKERS = 1
    STATS_MAX_WORKERS: int = int(getattr(C, "STATS_MAX_WORKERS", _DEFAULT_MAX_WORKERS))

    # Training window configuration (from constants.py)
    TRAINING_WINDOW_ROUNDS: int = int(getattr(C, "TRAINING_WINDOW_ROUNDS", 0) or 0)
    TRAINING_WINDOW_ENFORCE_MIN: bool = bool(getattr(C, "TRAINING_WINDOW_ENFORCE_MIN", True))
    TRAINING_WINDOW_MAX_ROUNDS: int = int(getattr(C, "TRAINING_WINDOW_MAX_ROUNDS", 0) or 0)

    # Overlay witness recording switches
    STATS_RECORD_OVERLAY_WITNESSES: bool = bool(getattr(C, "STATS_RECORD_OVERLAY_WITNESSES", True))
    STATS_OVERLAY_MIN_HITS_TO_RECORD: int = int(getattr(C, "STATS_OVERLAY_MIN_HITS_TO_RECORD", 3))

    STATS_OVERLAY_STORE_ALL_HITS: bool = bool(getattr(C, "STATS_OVERLAY_STORE_ALL_HITS", True))
    _ST_MAXH = getattr(C, "STATS_OVERLAY_MAX_CANDIDATES_PER_TS", 0)
    STATS_OVERLAY_MAX_CANDIDATES_PER_TS: int = int(_ST_MAXH) if _ST_MAXH is not None else 0

    # Error capture (stored in checkpoints as capped recent list)
    STATS_STORE_RECENT_ERRORS: bool = bool(getattr(C, "STATS_STORE_RECENT_ERRORS", True))
    STATS_RECENT_ERRORS_CAP: int = int(getattr(C, "STATS_RECENT_ERRORS_CAP", 200))

    # Candidate-grid export settings (some can be overridden by CLI)
    STATS_EXPORT_GRID_DEFAULT: bool = bool(getattr(C, "STATS_EXPORT_GRID", True))
    OUTPUT_REPORTS_DIR: Path = Path(getattr(C, "OUTPUT_REPORTS_DIR", Path("Output") / "Reports"))
    EXPORT_ROOT_DIR: Path = OUTPUT_REPORTS_DIR / "Exports" / "StatGrid"
    STATS_EXPORT_FLUSH_EVERY_STEPS: int = int(getattr(C, "STATS_EXPORT_FLUSH_EVERY_STEPS", CHECKPOINT_EVERY_STEPS))

    # Optional explicit run id; otherwise auto
    _EXPLICIT_RUN_ID = getattr(C, "STATS_EXPORT_RUN_ID", None)


    # ----------------------------------------------------------------------
    # Logging
    # ----------------------------------------------------------------------
    def _setup_stat_logging(log_dir: Path) -> Path:
        log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = log_dir / f"stat_{ts}.log"

        root = logging.getLogger()
        root.setLevel(logging.INFO)

        for h in list(root.handlers):
            root.removeHandler(h)

        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(logging.INFO)
        fh.setFormatter(fmt)

        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        sh.setFormatter(fmt)

        root.addHandler(fh)
        root.addHandler(sh)

        logging.getLogger("stat").info("Stat logging started. log_path=%s", log_path)
        return log_path


    log = logging.getLogger("stat")


    def _fmt_hms(seconds: float) -> str:
        """Format seconds as ``H:MM:SS`` (or ``M:SS``) — a token the GUI's ``eta=`` parser reads."""
        s = max(0.0, float(seconds))
        hh = int(s // 3600)
        mm = int((s % 3600) // 60)
        ss = int(s % 60)
        if hh > 0:
            return f"{hh:d}:{mm:02d}:{ss:02d}"
        return f"{mm:d}:{ss:02d}"


    # ----------------------------------------------------------------------
    # Training window helpers
    # ----------------------------------------------------------------------
    def _min_required_history_for_enabled_models() -> int:
        if "DynaMix" not in MODEL_NAMES:
            return 1
        reqs: List[int] = [1]

        if bool(getattr(C, "STATS_ENABLE_DYNAMIX", True)):
            pce_lags = int(getattr(C, "PCE_LAGS", 5))
            dm_min = max(10, pce_lags + 5)
            reqs.append(dm_min)

        if bool(getattr(C, "STATS_ENABLE_PCE", True)) and bool(getattr(C, "PCE_ENABLED", True)):
            pce_min_samples = int(getattr(C, "PCE_MIN_SAMPLES", 50))
            pce_lags = int(getattr(C, "PCE_LAGS", 5))
            reqs.append(pce_min_samples + pce_lags)

        if bool(getattr(C, "STATS_ENABLE_DARTS", True)) and bool(getattr(C, "DARTS_ENABLED", True)) and HAS_DARTS_CORE:
            in_len = int(getattr(C, "DARTS_INPUT_CHUNK_LENGTH", 12))
            out_len = int(getattr(C, "DARTS_OUTPUT_CHUNK_LENGTH", int(getattr(C, "FH", 1))))
            reqs.append(in_len + out_len + 1)

        reqs.append(int(MIN_STAT_HISTORY))
        return int(max(reqs))


    def _resolve_effective_training_window() -> Tuple[int, List[str]]:
        notes: List[str] = []

        w = int(TRAINING_WINDOW_ROUNDS)
        if w < 0:
            w = 0

        if w <= 0:
            notes.append("Training window disabled (full history, legacy behavior).")
            return 0, notes

        min_req = _min_required_history_for_enabled_models()
        if TRAINING_WINDOW_ENFORCE_MIN and w < min_req:
            notes.append(
                f"Training window requested={w} is below conservative minimum={min_req}; "
                f"auto-expanding effective window to {min_req}."
            )
            w = min_req

        if TRAINING_WINDOW_MAX_ROUNDS and TRAINING_WINDOW_MAX_ROUNDS > 0 and w > TRAINING_WINDOW_MAX_ROUNDS:
            notes.append(
                f"Effective window {w} exceeds TRAINING_WINDOW_MAX_ROUNDS={TRAINING_WINDOW_MAX_ROUNDS}; "
                f"capping to {TRAINING_WINDOW_MAX_ROUNDS}. (Models may skip if insufficient.)"
            )
            w = int(TRAINING_WINDOW_MAX_ROUNDS)

        if w < 0:
            w = 0

        notes.append(f"Effective training window: last {w} rounds.")
        return w, notes




    # ----------------------------------------------------------------------
    # Checkpointing
    # ----------------------------------------------------------------------
    def checkpoint_path(stats_dir: Path, step: int, *, run_id: str | None = None) -> Path:
        identifier = f"{step}_{run_id}" if run_id is not None else str(step)
        name = f"{CHECKPOINT_PREFIX}{identifier}{CHECKPOINT_SUFFIX}"
        if not _CHECKPOINT_NAME.fullmatch(name):
            raise ValueError(f"Invalid backtest checkpoint name: {name}")
        return Path(stats_dir) / name


    def validate_local_checkpoint_path(cp_path: Path, stats_dir: Path) -> Path:
        """Allow only numbered checkpoint files in the configured local Stats directory."""
        source = Path(cp_path)
        root = Path(stats_dir).resolve()
        candidate = source.resolve(strict=True)
        if candidate.parent != root or not candidate.is_file() or not _CHECKPOINT_NAME.fullmatch(candidate.name):
            raise ValueError(
                f"Checkpoint must be a numbered program checkpoint directly under {root}: {source}"
            )
        return candidate


    def save_checkpoint(stats_dir: Path, step: int, payload: dict, *, run_id: str | None = None) -> None:
        try:
            Path(stats_dir).mkdir(parents=True, exist_ok=True)
            cp = checkpoint_path(stats_dir, step, run_id=run_id)
            with temporary_replacement(cp) as temporary:
                with temporary.open("wb") as f:
                    pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)
            log.info("Checkpoint saved: %s (last_step=%d)", cp, step)
        except Exception:  # noqa: BLE001
            log.exception("Checkpoint save failed.")


    class _StatUnpickler(pickle.Unpickler):
        def find_class(self, module: str, name: str) -> Any:
            # Tolerate checkpoints pickled before stat.py moved into the package
            # (module was "__main__" or "stat" when run as a root script).
            if name == "RoundingMode" and module in ("__main__", "stat", __name__):
                return RoundingMode
            return super().find_class(module, name)


    def load_checkpoint(cp_path: Path) -> dict:
        """Load a pickle only after the caller has established local-file trust."""
        with open(cp_path, "rb") as f:
            return _StatUnpickler(f).load()


    def find_latest_checkpoint(stats_dir: Path, *, step: int | None = None) -> Optional[Path]:
        """Find the most recently written checkpoint, optionally at a specific step."""
        stats_dir = Path(stats_dir)
        if not stats_dir.is_dir():
            return None

        candidates: list[tuple[int, int, Path]] = []
        for p in stats_dir.iterdir():
            match = _CHECKPOINT_NAME.fullmatch(p.name)
            if match is None or not p.is_file():
                continue
            index = int(match[1])
            if step is not None and index != step:
                continue
            try:
                candidates.append((p.lstat().st_mtime_ns, index, p))
            except FileNotFoundError:
                continue

        return max(candidates)[2] if candidates else None


    def main() -> None:
        parser = argparse.ArgumentParser()
        parser.add_argument(
            "--resume",
            nargs="?",
            const="latest",
            help="Resume from checkpoint (optional: 'latest' or path or step index).",
        )
        parser.add_argument(
            "--statgrid-export",
            default="incremental",
            choices=list(EXPORT_MODE_VALUES),
            help="StatGrid export mode: none|incremental|full",
        )
        parser.add_argument(
            "--statgrid-dedupe",
            action="store_true",
            help="Store one row per distinct candidate value (carries rounding_ids); "
                 "re-expanded losslessly on load. Cuts export I/O ~7x.",
        )
        global MIN_STAT_HISTORY, STATS_MAX_WORKERS
        parser.add_argument("--warmup", type=int, default=MIN_STAT_HISTORY, help="First evaluated dataset index.")
        parser.add_argument("--workers", type=int, default=STATS_MAX_WORKERS)
        args = parser.parse_args()
        if args.warmup < C.STATS_MIN_HISTORY or args.workers < 1:
            parser.error(f"warmup must be >= {C.STATS_MIN_HISTORY} and workers >= 1")
        previous = MIN_STAT_HISTORY, STATS_MAX_WORKERS
        arguments = dict(resume=bool(args.resume), export=args.statgrid_export, dedupe=args.statgrid_dedupe,
                         warmup=args.warmup, workers=args.workers)
        with audit_attempt("stat", arguments, interrupt_exit=130) as attempt:
            try:
                MIN_STAT_HISTORY, STATS_MAX_WORKERS = args.warmup, args.workers
                run_statistics(args.resume, args.statgrid_export, dedupe=args.statgrid_dedupe)
            except ResumeHistoryError as exc:
                if attempt is not None:
                    attempt.fail("resume_refused", exc)
                parser.exit(1, f"{exc}\n")
            finally:
                MIN_STAT_HISTORY, STATS_MAX_WORKERS = previous
