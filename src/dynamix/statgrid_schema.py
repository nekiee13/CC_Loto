"""Consumer contract for Stage 2 exports and merged StatGrid databases."""
from __future__ import annotations

import json
import re
from pathlib import Path
from collections.abc import Iterable
from typing import Set

import numpy as np
import pandas as pd

from dynamix.lottery_rules import validate_truth_value

# Columns required by the optimizer pipeline
REQUIRED_COLS: Set[str] = {
    "dataset_index",
    "ts",
    "model",
    "rounding_id",
    "rounded",
    "true",
    "hit",
    "pred",
    "abs_err",
}
INT_COLS = ("dataset_index", "rounding_id", "rounded", "true", "hit", "step_num", "window_rounds")


def expand_deduped_grid(grid: pd.DataFrame) -> pd.DataFrame:
    """
    Re-expand a distinct-value (E7.1) grid back to legacy per-rounding-mode rows.

    A deduped grid (produced by ``build_candidate_grid_rows_deduped``) stores one row per
    distinct ``(dataset_index, ts, model, rounded)`` value, carrying the set of rounding ids
    that produced it in a ``rounding_ids`` column. The optimizer's candidate features
    (``consensus_count``, abs_err percentile, rank) depend on row multiplicity, so the grid
    must be expanded back to exactly one row per rounding id before scoring.

    If ``rounding_ids`` is absent the grid is already legacy-shaped and is returned unchanged
    (pass-through). Otherwise each row is exploded into one row per id, ``rounding_id`` is set
    to that id, the ``rounding_ids`` column is dropped, and rows are re-sorted to the legacy
    emission order: cells in first-appearance (TS_LIST x MODEL_NAMES) order, values ascending
    by ``rounding_id`` within each cell. This reproduces the legacy grid byte-for-byte.
    """
    if "rounding_ids" not in grid.columns:
        return grid

    work = grid.copy()
    work["rounding_id"] = work["rounding_ids"].apply(
        lambda s: [int(x) for x in str(s).split(",") if str(x).strip() != ""]
    )
    work = work.drop(columns=["rounding_ids"])
    work = work.explode("rounding_id", ignore_index=True)
    work["rounding_id"] = pd.to_numeric(work["rounding_id"], errors="coerce").astype(int)

    # Restore legacy ordering: group cells by first appearance, sort ids ascending within cell.
    group = work.groupby(["dataset_index", "ts", "model"], sort=False).ngroup()
    order = np.lexsort((work["rounding_id"].to_numpy(), group.to_numpy()))
    work = work.iloc[order]
    work = work.reset_index(drop=True)
    return work


def detect_schema(directory: Path, role: str) -> dict:
    path = directory / "schema.json"
    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError(f"Damaged StatGrid metadata {path}: missing link target") from None
        if role == "append baseline":
            raise ValueError(f"Missing database metadata: {path}") from None
        schema = {"schema_version": "0"}
    except (OSError, ValueError) as exc:
        raise ValueError(f"Damaged StatGrid metadata {path}: {exc}") from exc
    if not isinstance(schema, dict) or not isinstance(schema.get("schema_version"), str):
        raise ValueError(f"Damaged StatGrid metadata {path}: expected object with string schema_version")
    version = schema["schema_version"]
    allowed = {
        "export": ("0", "1.1"),
        "append baseline": ("db-1.0",),
        "optimizer": tuple(NORMALIZERS),
    }[role]
    if version not in allowed:
        reason = "wrong role" if version in NORMALIZERS else "unsupported version"
        raise ValueError(f"StatGrid {reason} {version!r} for {role} at {path}; supported: {', '.join(allowed)}")
    columns = schema.get("columns")
    if "columns" in schema and (
        not isinstance(columns, list)
        or not all(isinstance(c, str) for c in columns)
        or len(set(columns)) != len(columns)
    ):
        raise ValueError(f"Damaged StatGrid metadata {path}: invalid columns")
    if "dedupe" in schema and type(schema["dedupe"]) is not bool:
        raise ValueError(f"Invalid StatGrid dedupe flag in {path}")
    if "dedupe" in schema and (columns is None or schema["dedupe"] != ("rounding_ids" in columns)):
        raise ValueError(f"StatGrid schema dedupe/columns mismatch: {path}")
    suffix = " (legacy)" if version == "0" else ""
    print(f"[StatGrid] {directory}: schema {version}{suffix}", flush=True)
    if version == "db-1.0":
        print(
            f"[StatGrid] WARNING: {directory}: db-1.0 cannot prove candidate completeness. "
            "Earlier merges may have dropped rounding IDs. To verify completeness, "
            "rebuild from the original exports.",
            flush=True,
        )
    return schema


def normalize_stored(directory: Path, schema: dict, grid: pd.DataFrame) -> pd.DataFrame:
    return expand_deduped_grid(grid)


def normalize_v11(directory: Path, schema: dict, grid: pd.DataFrame) -> pd.DataFrame:
    if "dedupe" not in schema and "rounding_ids" not in grid:
        for _, cell in grid.groupby(["dataset_index", "ts", "model"], sort=False):
            if len(cell) != 7 or set(cell["rounding_id"]) != set(range(1, 8)):
                raise ValueError(
                    f"Ambiguous legacy StatGrid export at {directory}: schema 1.1 has no "
                    "dedupe flag or rounding_ids, and a cell lacks seven rounding modes; re-export this run"
                )
    return expand_deduped_grid(grid)


NORMALIZERS = {"0": normalize_stored, "1.1": normalize_v11, "db-1.0": normalize_stored}


def read_part(path: Path, *, header_only: bool = False) -> pd.DataFrame:
    try:
        return pd.read_csv(path, nrows=0 if header_only else None)
    except (OSError, EOFError, ValueError) as exc:
        raise ValueError(f"Unreadable StatGrid shard {path}: {exc}") from exc


def validate_list_headers(schema: dict, headers: Iterable[tuple[Path, Iterable[str]]]) -> None:
    expected = None if "columns" not in schema else "rounding_ids" in schema["columns"]
    for path, columns in headers:
        has_ids = "rounding_ids" in columns
        if expected is None:
            expected = has_ids
        if has_ids != expected:
            raise ValueError(f"Mixed StatGrid shard headers or schema mismatch: file={path}, column=rounding_ids")


def normalize_parts(directory: Path, schema: dict, loaded_parts: list[tuple[Path, pd.DataFrame]]) -> pd.DataFrame:
    validate_list_headers(schema, ((path, part.columns) for path, part in loaded_parts))
    present_int_cols = [c for c in INT_COLS if any(c in df.columns for _, df in loaded_parts)]
    for path, part in loaded_parts:
        missing = sorted(REQUIRED_COLS - set(part.columns))
        if missing:
            raise ValueError(f"Grid missing required columns: file={path}, row=header, column={missing[0]}, missing={missing}")
        for column in present_int_cols:
            if column not in part.columns:
                raise ValueError(
                    f"Malformed integer StatGrid field: file={path}, row=header, "
                    f"column={column}, value=<missing column>"
                )
            numeric = pd.to_numeric(part[column], errors="coerce")
            values = numeric.to_numpy(dtype=float)
            valid = np.isfinite(values) & (values == np.trunc(values)) & (
                values >= -(2**63)
            ) & (values < 2**63)
            bad_rows = np.flatnonzero(~valid)
            if len(bad_rows):
                row = int(bad_rows[0])
                raw_value = part.iloc[row][column]
                if isinstance(raw_value, np.generic):
                    raw_value = raw_value.item()
                raise ValueError(
                    f"Malformed integer StatGrid field: file={path}, row={row + 2}, "
                    f"column={column}, value={raw_value!r}"
                )
            part[column] = numeric.astype("int64")
        for row, (ts, value) in enumerate(zip(part["ts"], part["true"])):
            validate_truth_value(value, str(ts), context=f"file={path}, row={row + 2}, column=true")
        for column in ("pred", "abs_err"):
            numeric = pd.to_numeric(part[column], errors="coerce")
            values = numeric.to_numpy(dtype=float)
            bad_rows = np.flatnonzero(~np.isfinite(values))
            if len(bad_rows):
                row = int(bad_rows[0])
                raise ValueError(
                    f"Invalid StatGrid float: file={path}, row={row + 2}, "
                    f"column={column}, value={part.iloc[row][column]!r}"
                )
            part[column] = numeric.astype(float)
        for column in ("ts", "model"):
            invalid = part[column].isna() | part[column].astype(str).str.strip().eq("")
            if invalid.any():
                row = int(np.flatnonzero(invalid)[0])
                raise ValueError(f"Missing StatGrid identity: file={path}, row={row + 2}, column={column}")
        if "rounding_ids" in part.columns:
            for row, (representative, raw) in enumerate(zip(part["rounding_id"], part["rounding_ids"])):
                try:
                    ids = [int(token) for token in str(raw).split(",")]
                    valid = all(re.fullmatch(r"[+-]?\d+", token.strip()) for token in str(raw).split(","))
                    valid = valid and min(ids) == representative and len(set(ids)) == len(ids)
                    valid = valid and all(-(2**63) <= rid < 2**63 for rid in ids)
                except ValueError:
                    valid = False
                if not valid:
                    raise ValueError(
                        f"Malformed integer StatGrid field: file={path}, row={row + 2}, "
                        f"column=rounding_ids, value={raw!r}"
                    )

    grid = pd.concat([part for _, part in loaded_parts], ignore_index=True)
    grid = NORMALIZERS[schema["schema_version"]](directory, schema, grid)
    missing = REQUIRED_COLS - set(grid)
    if missing:
        raise ValueError(f"Grid missing required canonical columns at {directory}: {sorted(missing)}")
    # Expansion and concatenation can change pandas dtypes. Restore the Stage 3 contract.
    for c in INT_COLS:
        if c in grid.columns:
            grid[c] = pd.to_numeric(grid[c], errors="raise").astype(int)

    float_cols = ["pred", "abs_err"]
    for c in float_cols:
        if c in grid.columns:
            grid[c] = pd.to_numeric(grid[c], errors="raise").astype(float)

    str_cols = ["ts", "model", "step_label", "step_date", "run_id", "index_mode", "export_mode"]
    for c in str_cols:
        if c in grid.columns:
            grid[c] = grid[c].astype(str)

    return grid
