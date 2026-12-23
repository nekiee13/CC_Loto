"""StatGrid shard writing, provenance, and rebuilds."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Dict, Iterable, List

import pandas as pd

from .candidate_grid import ExportRow
from .naive_core import ANALYTIC_MODELS, NAIVE_MODELS, naive_seed
from .progress import emit_progress

# Mutable configuration and legacy patch points live in the public stat facade.


EXPORT_MODE_VALUES = ("none", "incremental", "full")


def _export_mode_normalize(v: str) -> str:
    v = (v or "").strip().lower()
    return v if v in EXPORT_MODE_VALUES else "incremental"


def _make_export_run_id(export_mode: str) -> str:
    # If constants provides explicit run-id, respect it.
    from . import stat as runtime

    if isinstance(runtime._EXPLICIT_RUN_ID, str) and runtime._EXPLICIT_RUN_ID.strip():
        base = runtime._EXPLICIT_RUN_ID.strip()
        if export_mode == "full" and not base.endswith("_full"):
            return base + "_full"
        if export_mode == "incremental" and not base.endswith("_inc") and not base.endswith("_full"):
            return base
        return base

    now = runtime.datetime.now()
    if any(model in runtime.MODEL_NAMES for model in NAIVE_MODELS + ANALYTIC_MODELS) and export_mode != "none":
        # All automatic naive exports share one namespace, including full and incremental.
        # Reserve before opening the writer so concurrent processes cannot reuse a shard.
        while True:
            family = "analytic" if set(runtime.MODEL_NAMES).intersection(ANALYTIC_MODELS) else "naive"
            run_id = "statgrid_" + now.strftime(f"%Y%m%d_%H%M%S_{family}_%f")
            try:
                (runtime.EXPORT_ROOT_DIR / run_id).mkdir(exist_ok=False)
                return run_id
            except FileExistsError:
                now += timedelta(microseconds=1)

    ts = now.strftime("%Y%m%d_%H%M%S")
    suffix = "full" if export_mode == "full" else "inc"
    return f"statgrid_{ts}_{suffix}"


class CandidateGridExporter:
    """
    Append-only exporter that buffers per-step grid rows and flushes them
    into gzipped CSV shards.

    Layout:
      Output/Reports/Exports/StatGrid/<run_id>/
        manifest.jsonl
        schema.json
        grid_part_000001.csv.gz
        grid_part_000002.csv.gz
        ...

    Flush strategy:
    - Flush interval controls shard sizes.
    """

    SCHEMA_VERSION = "1.1"
    COLUMNS = (
        "run_id", "dataset_index", "step_num", "step_label", "step_date", "ts",
        "model", "rounding_id", "pred", "rounded", "true", "hit", "abs_err",
        "window_rounds", "index_mode", "export_mode",
    )

    def __init__(self, root_dir: Path, run_id: str, flush_every_steps: int, *, dedupe: bool = False) -> None:
        self.run_id = str(run_id)
        self.dedupe = bool(dedupe)
        self.columns = list(self.COLUMNS) + (["rounding_ids"] if self.dedupe else [])
        self.flush_every_steps = max(1, int(flush_every_steps))
        self.base_dir = Path(root_dir) / self.run_id
        self.base_dir.mkdir(parents=True, exist_ok=True)

        self.manifest_path = self.base_dir / "manifest.jsonl"
        self.schema_path = self.base_dir / "schema.json"

        self._buffer: List[ExportRow] = []
        self._part_idx: int = 0
        self._steps_since_flush: int = 0
        self.part_hashes = {}
        self.completed_events = []
        self.failed_cells = []

        self._write_schema_once()

    @property
    def export_dir(self) -> Path:
        return self.base_dir

    def _write_schema_once(self) -> None:
        from . import stat as runtime

        analytic = [model for model in runtime.MODEL_NAMES if model in ANALYTIC_MODELS]
        if self.schema_path.exists():
            existing = json.loads(self.schema_path.read_text(encoding="utf-8"))
            if existing.get("analytic_models", []) != analytic:
                raise ValueError("StatGrid analytic summary conflicts with existing export")
            if existing.get("dedupe") is not self.dedupe or existing.get("columns") != self.columns:
                raise ValueError(f"StatGrid schema conflicts with exporter mode: {self.schema_path}")
            return

        schema = {
            "schema_version": self.SCHEMA_VERSION,
            "dedupe": self.dedupe,
            "created_at": runtime.datetime.now().isoformat(timespec="seconds"),
            "columns": self.columns,
            "notes": (
                "Candidate grid for optimization; one row per distinct candidate value, "
                "with rounding_ids for lossless expansion."
                if self.dedupe else
                "Candidate grid for optimization; one row per (step, ts, model, rounding)."
            ),
        }
        if "naive-freq" in runtime.MODEL_NAMES:
            schema["naive_frequency_seed"] = naive_seed()
        if analytic:
            schema["analytic_models"] = analytic
        self.schema_path.write_text(json.dumps(schema, indent=2), encoding="utf-8")

    def add_rows(self, rows: Iterable[ExportRow]) -> None:
        incoming = list(rows)
        allowed = set(self.columns)
        for row in incoming:
            if ("rounding_ids" in row) is not self.dedupe:
                raise ValueError(
                    f"StatGrid row does not match exporter dedupe mode: run_id={self.run_id}"
                )
            extra = set(row) - allowed
            if extra:
                raise ValueError(f"Unexpected StatGrid columns for run_id={self.run_id}: {sorted(extra)}")
        self._buffer.extend(incoming)
        from .run_audit import current_attempt

        audit = current_attempt()
        if audit is not None and audit.record["command"] == "stat":
            audit.record["grid_rows"] = (audit.record["grid_rows"] or 0) + len(incoming)

    def step_completed(self) -> None:
        self._steps_since_flush += 1
        if self._steps_since_flush >= self.flush_every_steps:
            self.flush()

    def observe_event(self, event, errors):
        from . import stat as runtime

        self.completed_events.append(event)
        for error in errors:
            model = str(error.get("model", "")).removeprefix("Darts:")
            if model in runtime.MODEL_NAMES and error.get("ts") in runtime.TS_LIST:
                self.failed_cells.append((event, model, error["ts"]))

    def publish_coverage(self, segments):
        from . import stat as runtime

        skipped = []
        if not getattr(runtime.C, "STATS_ENABLE_DYNAMIX", True):
            skipped.append("DynaMix")
        if not (getattr(runtime.C, "STATS_ENABLE_PCE", True) and getattr(runtime.C, "PCE_ENABLED", True)):
            skipped.append("PCE")
        if not (getattr(runtime.C, "STATS_ENABLE_DARTS", True) and getattr(runtime.C, "DARTS_ENABLED", True)
                and runtime.HAS_DARTS_CORE):
            skipped.extend(runtime.DARTS_MODEL_TYPES)
        plan = dict(version=1, parts=self.part_hashes, events=self.completed_events,
                    models=list(runtime.MODEL_NAMES), positions=list(runtime.TS_LIST), failures=self.failed_cells,
                    skipped_models=sorted(set(skipped).intersection(runtime.MODEL_NAMES)),
                    training_segments=segments, input_csv_sha256=segments[-1]["input_csv_sha256"])
        with NamedTemporaryFile(dir=self.base_dir, delete=False, mode="w", encoding="utf-8") as file:
            json.dump(plan, file)
        Path(file.name).replace(self.base_dir / "coverage.json")

    def flush(self) -> None:
        from . import stat as runtime

        if not self._buffer:
            self._steps_since_flush = 0
            return

        self._part_idx += 1
        part_name = f"grid_part_{self._part_idx:06d}.csv.gz"
        part_path = self.base_dir / part_name

        with gzip.open(part_path, "wt", encoding="utf-8", newline="") as gz:
            writer = csv.DictWriter(gz, fieldnames=self.columns, extrasaction="raise")
            writer.writeheader()
            for r in self._buffer:
                writer.writerow(r)

        with part_path.open("rb") as stream:
            self.part_hashes[part_name] = hashlib.file_digest(stream, "sha256").hexdigest()
        manifest_rec = {
            "ts": runtime.datetime.now().isoformat(timespec="seconds"),
            "run_id": self.run_id,
            "part": part_name,
            "rows": len(self._buffer),
        }
        with self.manifest_path.open("a", encoding="utf-8") as mf:
            mf.write(json.dumps(manifest_rec) + "\n")

        runtime.log.info("[STAT-EXPORT] Wrote %d rows to %s", len(self._buffer), part_path)
        self._buffer.clear()
        self._steps_since_flush = 0


def rebuild_full_export_from_checkpoint_coverage(
    *,
    ts_df: pd.DataFrame,
    executor: ProcessPoolExecutor,
    exporter: CandidateGridExporter,
    export_run_id: str,
    export_mode: str,
    effective_window: int,
    export_end_index_inclusive: int,
    dedupe: bool = False,
) -> None:
    """
    Recompute forecasts and export candidate grid for indices:
        i in [MIN_STAT_HISTORY, export_end_index_inclusive]

    This is required because checkpoints do not store per-step model predictions.
    """
    from . import stat as runtime

    _build = runtime.build_candidate_grid_rows_deduped if dedupe else runtime.build_candidate_grid_rows
    if export_end_index_inclusive < runtime.MIN_STAT_HISTORY:
        runtime.log.info("[STAT-EXPORT] Full rebuild skipped: export_end_index_inclusive < MIN_STAT_HISTORY.")
        return

    total = (export_end_index_inclusive - runtime.MIN_STAT_HISTORY) + 1
    runtime.log.info(
        "[STAT-EXPORT] FULL rebuild export starting: indices [%d..%d] (%d steps). export_dir=%s",
        runtime.MIN_STAT_HISTORY,
        export_end_index_inclusive,
        total,
        exporter.export_dir,
    )
    runtime.log.info(
        f"[STAT] StatGrid FULL export rebuild: {total} steps "
        f"(indices {runtime.MIN_STAT_HISTORY}..{export_end_index_inclusive})."
    )

    from .backtest import _audit_step
    from .run_audit import current_attempt

    audit = current_attempt()
    fh = int(getattr(runtime.C, "FH", 1))
    t0 = time.time()
    rebuild_error_state: Dict[str, Any] = {"error_counts": runtime.init_error_counts(), "recent_errors": []}

    for n, i in enumerate(range(runtime.MIN_STAT_HISTORY, export_end_index_inclusive + 1), start=1):
        history_df = runtime._slice_history(ts_df, end_idx=i, window_rounds=effective_window)
        true_row = ts_df.iloc[i]
        try:
            step_date = ts_df.index[i]
        except Exception:
            step_date = "N/A"

        forecasts, worker_errors = runtime.collect_model_forecasts_for_step(
            history_df=history_df,
            executor=executor,
            forecast_horizon=fh,
        )
        if worker_errors:
            runtime._log_worker_errors(worker_errors, state=rebuild_error_state, dataset_index=i, step_num=n)

        rows = _build(
            run_id=export_run_id,
            export_mode=export_mode,
            model_forecasts=forecasts,
            true_row=true_row,
            dataset_index=i,
            step_num=(i - runtime.MIN_STAT_HISTORY + 1),
            step_date=step_date,
            effective_window=effective_window,
        )
        exporter.add_rows(rows)
        if isinstance(exporter, runtime.CandidateGridExporter):
            exporter.observe_event(i, worker_errors)
        exporter.step_completed()
        _audit_step(audit, forecasts)

        if n == 1 or n % max(1, runtime.STATS_PROGRESS_EVERY_STEPS) == 0:
            elapsed = time.time() - t0
            pct = (n / total) * 100.0
            runtime.log.info(f"[STAT] Full export rebuild progress: {n}/{total} ({pct:5.1f}%) | Elapsed: {elapsed:7.1f}s")
            emit_progress("stat-rebuild", n, total, logger=runtime.log)

    exporter.flush()
    rebuild_counts = rebuild_error_state["error_counts"]
    runtime.log.info(
        "[STAT-EXPORT] FULL rebuild diagnostics: worker_errors=%d non_finite_predictions=%d",
        int(rebuild_counts.get("total", 0)),
        int(rebuild_counts.get("non_finite_predictions", 0)),
    )
    runtime.log.info("[STAT-EXPORT] FULL rebuild export completed. export_dir=%s", exporter.export_dir)
    runtime.log.info("[STAT] StatGrid FULL export rebuild: DONE.")
