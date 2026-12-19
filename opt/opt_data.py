# -----------------------
# opt/opt_data.py
# -----------------------
from __future__ import annotations

import bisect
import hashlib
import io
import json
import math
from numbers import Integral
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, TypedDict

import pandas as pd

from dynamix.lottery_rules import validate_truth_value
from dynamix.coverage_map import load_plan
from dynamix.naive_core import ANALYTIC_MODELS
from dynamix.statgrid_schema import (
    INT_COLS as INT_COLS,
    REQUIRED_COLS as REQUIRED_COLS,
    detect_schema,
    expand_deduped_grid as expand_deduped_grid,
    normalize_parts,
    read_part,
)

from .opt_config import OptConfig


class _SliceMembership(TypedDict):
    slice_mode: str
    N_steps_total: int
    train_frac: float | None
    train_end_step_pos: int
    eval_start_step_pos: int
    eval_end_step_pos: int
    train_steps_dataset_index: list[int]
    eval_steps_dataset_index: list[int]


class _WalkForwardFold(_SliceMembership):
    fold: int
    start_position: int


class _WalkForwardPlan(TypedDict):
    folds: list[_WalkForwardFold]
    dropped_tail: list[int]


def list_run_ids(cfg: OptConfig) -> List[str]:
    """
    Returns run-id directory names under cfg.exports_dir (Output/Reports/Exports/StatGrid/<run_id>/).
    """
    root = Path(cfg.exports_dir)
    if not root.exists():
        return []
    return sorted([p.name for p in root.iterdir() if p.is_dir()])


def load_statgrid_run(
    cfg: OptConfig, run_id: str, *, coverage_plan: dict[str, object] | None = None,
) -> pd.DataFrame:
    """Load the grid. If requested, return verified reporting metadata in a separate dict."""
    run_dir = Path(cfg.exports_dir) / str(run_id)
    if not run_dir.is_dir():
        raise FileNotFoundError(f"StatGrid run dir not found: {run_dir}")
    schema = detect_schema(run_dir, "optimizer")
    parts = sorted(run_dir.glob("grid_part_*.csv.gz")) or sorted(run_dir.glob("grid_part_*.csv"))
    if not parts:
        raise FileNotFoundError(f"No grid_part_*.csv.gz (or .csv) under: {run_dir}")
    if coverage_plan is not None:
        coverage_plan.clear()
    plan: dict[str, object] | None = load_plan(run_dir) if coverage_plan is not None else None
    part_hashes = plan.get("parts") if plan else None
    if (
        coverage_plan is not None and plan and isinstance(part_hashes, dict)
        and set(part_hashes) == {p.name for p in parts}
    ):
        loaded = []
        matched = True
        for path in parts:
            data = path.read_bytes()
            matched &= hashlib.sha256(data).hexdigest() == part_hashes[path.name]
            loaded.append((path, pd.read_csv(io.BytesIO(data),
                                             compression="gzip" if path.suffix == ".gz" else None)))
        grid = normalize_parts(run_dir, schema, loaded)
        if matched:
            coverage_plan.update(plan)
    else:
        grid = normalize_parts(run_dir, schema, [(path, read_part(path)) for path in parts])
    if grid.empty:
        raise ValueError(f"Loaded grid is empty for run_id={run_id} under {run_dir}")

    # --- Minimal sanity checks ---
    if cfg.ts_list:
        bad_ts = sorted(set(grid["ts"].unique().tolist()) - set(cfg.ts_list))
        if bad_ts:
            print(f"[opt_data] WARNING: grid contains TS values not in cfg.ts_list: {bad_ts}", flush=True)

    if int(grid["dataset_index"].max()) == 0 and int(grid["dataset_index"].min()) == 0:
        print("[opt_data] WARNING: dataset_index appears to be all zeros after type coercion.", flush=True)

    if "naive_frequency_seed" in schema:
        grid.attrs["naive_frequency_seed"] = schema["naive_frequency_seed"]
    return grid


def _sha256_bytes(b: bytes) -> str:
    h = hashlib.sha256()
    h.update(b)
    return h.hexdigest()


def compute_grid_fingerprint(grid: pd.DataFrame, ts_list: List[str], sample_steps: int = 25) -> Dict[str, Any]:
    """
    Computes a deterministic fingerprint to support resume-safety:
      - steps_hash: hash of ordered unique dataset_index values
      - schema_hash: hash of column names + dtypes
      - sample_true_hash: hash of a deterministic sample of (dataset_index, ts, true)

    Args:
        grid: full grid dataframe
        ts_list: expected TS order
        sample_steps: number of steps from head and tail used in sample_true_hash

    Returns:
        dict with fingerprint fields
    """
    steps = sorted(pd.unique(grid["dataset_index"]).tolist())
    steps_hash = _sha256_bytes(("|".join(str(int(x)) for x in steps)).encode("utf-8"))

    cols = sorted(list(grid.columns))
    dtypes = {c: str(grid[c].dtype) for c in cols}
    schema_hash = _sha256_bytes(json.dumps({"cols": cols, "dtypes": dtypes}, sort_keys=True).encode("utf-8"))

    k = max(1, int(sample_steps))
    sample_indices: List[int] = []
    sample_indices.extend([int(x) for x in steps[: min(k, len(steps))]])
    if len(steps) > k:
        sample_indices.extend([int(x) for x in steps[-min(k, len(steps)) :]])
    sample_indices = sorted(set(sample_indices))

    g = grid[grid["dataset_index"].isin(sample_indices)][["dataset_index", "ts", "true"]].copy()
    g["dataset_index"] = pd.to_numeric(g["dataset_index"], errors="raise").astype(int)
    g["ts"] = g["ts"].astype(str)
    g["true"] = [
        validate_truth_value(value, ts, context=f"dataset_index={index}")
        for index, ts, value in g.itertuples(index=False, name=None)
    ]

    # Detect inconsistent truths within a (dataset_index, ts)
    truth_nunique = g.groupby(["dataset_index", "ts"], dropna=False)["true"].nunique()
    inconsistent_keys = truth_nunique[truth_nunique > 1]
    inconsistent_set: Set[Tuple[int, str]] = set((int(di), str(ts)) for (di, ts) in inconsistent_keys.index.tolist())

    truth_first = g.groupby(["dataset_index", "ts"], dropna=False)["true"].first()

    # Deterministic sample rows in ts_list order
    sample_rows: List[str] = []
    for idx in sample_indices:
        for ts in ts_list:
            key = (int(idx), str(ts))
            if key in inconsistent_set:
                sample_rows.append(f"{idx}:{ts}=INCONSISTENT")
                continue
            if key in truth_first.index:
                sample_rows.append(f"{idx}:{ts}={int(truth_first.loc[key])}")
            else:
                sample_rows.append(f"{idx}:{ts}=NA")

    sample_true_hash = _sha256_bytes(("|".join(sample_rows)).encode("utf-8"))

    analytic = sorted(set(grid["model"].unique()).intersection(ANALYTIC_MODELS)) if "model" in grid else []
    return {
        **({"analytic_models": analytic} if analytic else {}),
        "n_rows": int(len(grid)),
        "n_steps": int(len(steps)),
        "min_dataset_index": int(min(steps)) if steps else None,
        "max_dataset_index": int(max(steps)) if steps else None,
        "steps_hash": steps_hash,
        "schema_hash": schema_hash,
        "sample_true_hash": sample_true_hash,
    }


def plan_walk_forward(steps_ordered: List[int], train_size: int, eval_size: int) -> _WalkForwardPlan:
    """Split ordered unique draw identities into fixed rolling TRAIN and complete EVAL windows.

    Window positions in the returned slices are one-based relative to that window.
    start_position locates it in the full input, also one-based.
    """
    for label, size in (("train_size", train_size), ("eval_size", eval_size)):
        if isinstance(size, bool) or not isinstance(size, Integral) or size < 1:
            raise ValueError(f"{label} must be a positive integer number of draws")
    if any(isinstance(i, bool) or not isinstance(i, Integral) for i in steps_ordered):
        raise ValueError("Draw identities must be integers")
    steps = list(map(int, steps_ordered))
    if any(a >= b for a, b in zip(steps, steps[1:])):
        raise ValueError("Draw identities must be unique and strictly increasing")
    width = train_size + eval_size
    if len(steps) < width:
        raise ValueError(f"No complete fold: need {train_size} TRAIN + {eval_size} EVAL draws, have {len(steps)}")

    folds: list[_WalkForwardFold] = []
    for start in range(0, len(steps) - width + 1, eval_size):
        window = steps[start : start + width]
        membership = resolve_slices(window, train_frac=None, train_end_step=train_size,
                                    eval_start_step=None, eval_end_step=None)
        folds.append({"fold": len(folds) + 1, "start_position": start + 1, **membership})
    return {"folds": folds, "dropped_tail": steps[train_size + len(folds) * eval_size:]}


def resolve_slices(
    steps_ordered: List[int],
    *,
    train_frac: Optional[float],
    train_end_step: Optional[int],
    eval_start_step: Optional[int],
    eval_end_step: Optional[int],
    slice_mode: str = "pos",
) -> _SliceMembership:
    """
    Resolve TRAIN/EVAL slices from an ordered list of dataset_index steps.

    slice_mode:
      - "pos"   : train_end_step / eval_* interpreted as 1-based POSITIONS in steps_ordered (legacy behavior)
      - "index" : train_end_step / eval_* interpreted as literal dataset_index VALUES (inclusive bounds)

    Returns:
      A dict with:
        - slice_mode
        - N_steps_total
        - train_frac (effective)
        - train_end_step_pos / eval_start_step_pos / eval_end_step_pos  (positions; best-effort for "index")
        - train_steps_dataset_index
        - eval_steps_dataset_index
    """
    mode = str(slice_mode).strip().lower()
    if mode not in {"pos", "index"}:
        raise ValueError("--slice-mode must be one of: pos, index")

    N = len(steps_ordered)
    if N <= 0:
        raise ValueError("No steps in grid.")

    steps = [int(x) for x in steps_ordered]

    def clamp_pos_1based(p: int) -> int:
        return max(1, min(N, int(p)))

    def pos_from_index_value_rightmost_le(v: int) -> int:
        """
        Return 0..N position COUNT such that steps[:pos] are <= v.
        Equivalent to bisect_right.
        """
        return int(bisect.bisect_right(steps, int(v)))

    def pos_from_index_value_leftmost_ge(v: int) -> int:
        """
        Return 1..N+1 as a 1-based START position for first step >= v.
        If all steps < v, returns N+1.
        """
        i0 = int(bisect.bisect_left(steps, int(v)))  # 0..N
        return int(i0 + 1)  # 1..N+1

    # ---- TRAIN end (position count) ----
    train_frac_used: Optional[float] = None

    if train_end_step is not None:
        if mode == "pos":
            train_end_pos = clamp_pos_1based(int(train_end_step))  # 1..N
        else:
            # "index" mode: dataset_index upper bound (inclusive); may yield 0..N
            train_end_pos = pos_from_index_value_rightmost_le(int(train_end_step))
        train_frac_used = None
    elif train_frac is not None:
        tf = float(train_frac)
        if not (0.0 < tf <= 1.0):
            raise ValueError("--train-frac must be in (0,1].")
        if tf >= 1.0:
            train_end_pos = N
        else:
            train_end_pos = int(math.floor(tf * N))
            if train_end_pos < 1:
                train_end_pos = 1
        train_frac_used = tf
    else:
        train_end_pos = N
        train_frac_used = None

    # train_end_pos semantics:
    # - "pos"   : 1..N (1-based inclusive end position)
    # - "index" : 0..N (count of steps <= bound)
    train_steps = steps[: int(train_end_pos)]

    # ---- EVAL slice ----
    if mode == "pos":
        if eval_start_step is None:
            eval_start_pos = int(train_end_pos) + 1
        else:
            eval_start_pos = int(eval_start_step)

        eval_end_pos = N if eval_end_step is None else int(eval_end_step)

        if eval_start_pos > N:
            eval_steps: List[int] = []
            eval_start_pos_clamped = N + 1
            eval_end_pos_clamped = N
        else:
            eval_start_pos_clamped = clamp_pos_1based(eval_start_pos)
            eval_end_pos_clamped = clamp_pos_1based(eval_end_pos)
            if eval_end_pos_clamped < eval_start_pos_clamped:
                eval_steps = []
            else:
                eval_steps = steps[eval_start_pos_clamped - 1 : eval_end_pos_clamped]

        return {
            "slice_mode": mode,
            "N_steps_total": int(N),
            "train_frac": train_frac_used,
            "train_end_step_pos": int(train_end_pos),
            "eval_start_step_pos": int(eval_start_pos_clamped),
            "eval_end_step_pos": int(eval_end_pos_clamped),
            "train_steps_dataset_index": [int(x) for x in train_steps],
            "eval_steps_dataset_index": [int(x) for x in eval_steps],
        }

    # ---- index mode defaults ----
    # Defaults:
    # - if eval_start_step omitted:
    #     - if train_end_step given: start at first step > train_end_step
    #     - else: start at first step after training prefix (position train_end_pos + 1)
    # - if eval_end_step omitted: use max dataset_index
    if eval_end_step is None:
        eval_end_value = steps[-1]
    else:
        eval_end_value = int(eval_end_step)

    if eval_start_step is None:
        if train_end_step is not None:
            start_pos_1based = pos_from_index_value_leftmost_ge(int(train_end_step) + 1)
        else:
            start_pos_1based = int(train_end_pos) + 1
    else:
        start_pos_1based = pos_from_index_value_leftmost_ge(int(eval_start_step))

    end_pos_count = pos_from_index_value_rightmost_le(eval_end_value)  # 0..N
    eval_end_pos_1based = int(end_pos_count)  # 0..N (inclusive end position as a 1-based number)

    # Clamp start to 1..N+1 (N+1 => empty)
    start_pos_1based = max(1, min(N + 1, int(start_pos_1based)))
    # Clamp end to 0..N (0 => empty)
    eval_end_pos_1based = max(0, min(N, int(eval_end_pos_1based)))

    if start_pos_1based > N or eval_end_pos_1based < start_pos_1based:
        eval_steps = []
    else:
        eval_steps = steps[start_pos_1based - 1 : eval_end_pos_1based]

    return {
        "slice_mode": mode,
        "N_steps_total": int(N),
        "train_frac": train_frac_used,
        "train_end_step_pos": int(train_end_pos),
        "eval_start_step_pos": int(start_pos_1based),
        "eval_end_step_pos": int(eval_end_pos_1based),
        "train_steps_dataset_index": [int(x) for x in train_steps],
        "eval_steps_dataset_index": [int(x) for x in eval_steps],
    }
