# ------------------------
# run_cli.py
# ------------------------
"""
CLI entry point for the DynaMix Lottery Forecasting System.

Assumed repo layout (recommended):
  repo_root/
    run_cli.py              (this file; entrypoint)
    src/
      dynamix/
        __init__.py
        constants.py
        data_utils.py
        dynamix_core.py
        pce_narx.py
        darts_core.py        (optional dependency boundary)
        plotting.py
    tools/
    tests/

This entrypoint adds repo_root/src to sys.path so imports work without installing the package.
"""

from __future__ import annotations

import argparse
import logging
import warnings
from typing import Any, Iterator, List, Optional, Tuple

import pandas as pd


# ----------------------------------------------------------------------
# Project imports (package entrypoint: dynamix.entrypoints.run_cli)
# ----------------------------------------------------------------------
from dynamix import constants as C  # type: ignore
from dynamix.domain import round_clamp_ball
from dynamix import data_utils as DU  # type: ignore
from dynamix.families import DynamixFamily, PceFamily
from dynamix.family_dispatch import ForecastModel, include_registry_extensions, load_legacy_wrappers, registry_models
from dynamix.naive_core import ANALYTIC_MODELS, LEGACY_MODELS, NAIVE_MODELS, naive_seed, predict, selected_models

ACTIVE_MODELS = include_registry_extensions(selected_models())
DartCore = load_legacy_wrappers() if "DynaMix" in ACTIVE_MODELS else None


def _naive_rows(frame: pd.DataFrame, horizon: int) -> List[List[str]]:
    rows = []
    for model in ACTIVE_MODELS:
        if model in NAIVE_MODELS + ANALYTIC_MODELS:
            forecasts = [predict(model, col, frame[col], horizon, naive_seed()) for col in frame]
            for step in range(horizon):
                values = [str(float(forecast[step])) if model == "analytic-mean"
                          else str(int(forecast[step])) for forecast in forecasts]
                rows.append([model, f"t+{step + 1}", *values])
    return rows


# ----------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("pytorch_lightning").setLevel(logging.WARNING)
logging.getLogger("darts").setLevel(logging.WARNING)
warnings.filterwarnings("ignore")
log = logging.getLogger("CLI")


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
_is_event_mode = C._is_event_mode


def _format_forecast_index_label(idx0: Any, *, index_name: Optional[str] = None) -> str:
    """Format the forecast step label (Date or Event/Step)."""
    if _is_event_mode():
        name = (index_name or "").strip().lower()
        val_str = str(idx0)

        if "forecast" in name and "step" in name:
            return f"Step={val_str}"
        if val_str.isdigit():
            return f"EventID={val_str}"
        return val_str

    try:
        return idx0.strftime(getattr(C, "DATE_FORMAT", "%d/%m/%Y"))
    except Exception:
        return str(idx0)


def format_ball_val(val: Any, ts: str) -> str:
    """Format a ball or a missing token, preserving legacy CLI text labels."""
    ball = round_clamp_ball(ts, val)
    if ball is not None:
        return str(ball)
    if isinstance(val, str):
        try:
            float(val)
        except ValueError:
            return val
    return "N/A"


def get_first_forecast_step(
    forecast_df: Optional[pd.DataFrame],
    col_name: str,
) -> Tuple[str, Any]:
    """Extracts (label_str, raw_value) for the first step."""
    if forecast_df is None or forecast_df.empty:
        return ("N/A", None)

    idx0 = forecast_df.index[0]
    idx_name = getattr(forecast_df.index, "name", None)
    label_str = _format_forecast_index_label(idx0, index_name=str(idx_name) if idx_name is not None else None)

    # Prefer requested column
    if col_name in forecast_df.columns:
        return (label_str, forecast_df[col_name].iloc[0])

    # PCE fallback
    if "PCE_Pred" in forecast_df.columns:
        return (label_str, forecast_df["PCE_Pred"].iloc[0])

    # First column fallback
    try:
        return (label_str, forecast_df.iloc[0, 0])
    except Exception:
        return (label_str, None)


def _selected_forecast_models() -> Iterator[ForecastModel | None]:
    """Yield the configured models and the legacy skipped-Darts row when appropriate."""
    darts_enabled = DartCore is not None and bool(getattr(C, "DARTS_ENABLED", True))
    reported_skip = False
    for model in registry_models():
        if model.name not in ACTIVE_MODELS:
            continue
        if model.architecture is not None and not darts_enabled:
            if not reported_skip:
                yield None
                reported_skip = True
        else:
            yield model


def _log_label(model: ForecastModel) -> str:
    if model.architecture is not None:
        return f"Darts-{model.name}"
    if isinstance(model.family, PceFamily):
        return "PCE-NARX"
    return model.name


def _apply_training_window(df: pd.DataFrame, window_rounds: int) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    w = int(window_rounds)
    if w <= 0 or len(df) <= w:
        return df
    return df.tail(w).copy()


def resolve_effective_training_window(cli_window: Optional[int], no_window: bool) -> int:
    if no_window:
        return 0
    if cli_window is not None:
        return max(0, int(cli_window))
    try:
        return max(0, int(getattr(C, "TRAINING_WINDOW_ROUNDS", 0) or 0))
    except Exception:
        return 0


def _announce_window(w: int) -> None:
    if w <= 0:
        print("[CLI] Training window: DISABLED (full history).")
    else:
        print(f"[CLI] Training window: last {w} rounds (rows).")


def _set_runtime_window(effective_window: int) -> None:
    """Best-effort: keep runtime config consistent across modules."""
    try:
        setattr(C, "TRAINING_WINDOW_ROUNDS", int(effective_window))
    except Exception:
        pass


# ----------------------------------------------------------------------
# Single Mode (Univariate Focus)
# ----------------------------------------------------------------------
def run_single_mode(ts_df: pd.DataFrame, target_col: str, fh: int, effective_window: int) -> None:
    """Runs DynaMix, PCE, and ALL Darts models for a single series."""
    print(f"\n--- Single Mode: Forecasting {target_col} (Horizon={fh}) ---\n")
    _announce_window(effective_window)
    _set_runtime_window(effective_window)

    ts_win = _apply_training_window(ts_df[[target_col]], effective_window)

    rows = _naive_rows(ts_win, fh)
    if "DynaMix" not in ACTIVE_MODELS:
        print("\n[Final Forecast Result]")
        DU.print_markdown_table(["Model", "Step", target_col], rows)
        return

    for model in _selected_forecast_models():
        if model is None:
            rows.append(["Darts (All)", "Skipped", "Module Missing/Disabled"])
            continue
        label = _log_label(model)
        log.info("Running %s...", label)
        try:
            result = model.run(ts_win, target_col, fh)
            step, value = get_first_forecast_step(result.frame, result.value_column)
            rows.append([model.name, step, format_ball_val(value, target_col)])
        except Exception as error:
            log.error("%s failed: %s", label, error)
            rows.append([model.name, "N/A", "N/A"])

    headers = ["Model", "Event/Step" if _is_event_mode() else "Date", target_col]
    print("\n[Final Forecast Result]")
    DU.print_markdown_table(headers, rows)


# ----------------------------------------------------------------------
# Batch Mode (All Series, All Models)
# ----------------------------------------------------------------------
def _multivariate_row(model: ForecastModel, frame: pd.DataFrame, columns: List[str], horizon: int) -> List[str]:
    log.info("Running DynaMix (Multivariate baseline call)...")
    row: List[str] = [model.name]
    try:
        result = model.run(frame, columns[0], horizon)
        forecast = result.frame
        step, _ = get_first_forecast_step(forecast, columns[0])
        row.append(step)
        if forecast is not None and not forecast.empty:
            for col in columns:
                row.append(format_ball_val(forecast[col].iloc[0] if col in forecast.columns else None, col))
        else:
            row.extend(["N/A"] * len(columns))
    except Exception as error:
        log.error("DynaMix failed: %s", error)
        row.append("N/A")
        row.extend(["N/A"] * len(columns))
    return row


def _per_series_row(model: ForecastModel, frame: pd.DataFrame, columns: List[str], horizon: int) -> List[str]:
    label = _log_label(model)
    log.info("Running %s...", label)
    first_step = "N/A"
    values = []
    for col in columns:
        try:
            result = model.run(frame[[col]], col, horizon)
            step, value = get_first_forecast_step(result.frame, result.value_column)
            if first_step == "N/A":
                first_step = step
            values.append(format_ball_val(value, col))
        except Exception as error:
            if isinstance(model.family, PceFamily):
                log.error("PCE failed for %s: %s", col, error)
            else:
                log.error("%s failed on %s: %s", label, col, error)
            values.append("N/A")
    return [model.name, first_step, *values]


def run_batch_mode(ts_df: pd.DataFrame, fh: int, effective_window: int) -> None:
    """Runs forecasts for ALL series using ALL models (DynaMix, PCE, All Darts)."""
    print(f"\n--- Batch Mode: Forecasting All Series (Horizon={fh}) ---\n")
    _announce_window(effective_window)
    _set_runtime_window(effective_window)

    ts_cols = list(getattr(C, "TS_COLUMNS", []))
    if not ts_cols:
        log.error("C.TS_COLUMNS is empty.")
        return

    ts_win = _apply_training_window(ts_df, effective_window)

    rows = _naive_rows(ts_win, fh)
    if "DynaMix" not in ACTIVE_MODELS:
        print("\n[Batch Forecast Matrix]")
        DU.print_markdown_table(["Model", "Step"] + ts_cols, rows)
        return

    for model in _selected_forecast_models():
        if model is None:
            rows.append(["Darts", "Skipped"] + ["Disabled/Missing"] * len(ts_cols))
        elif isinstance(model.family, DynamixFamily):
            rows.append(_multivariate_row(model, ts_win, ts_cols, fh))
        else:
            rows.append(_per_series_row(model, ts_win, ts_cols, fh))

    headers = ["Model", "Event/Step" if _is_event_mode() else "Date"] + ts_cols
    print("\n[Batch Forecast Matrix]")
    DU.print_markdown_table(headers, rows)


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="DynaMix Lottery Forecast CLI",
        epilog="DYNAMIX_MODELS selects legacy (default), mixed, naive, naive-last, naive-freq, "
               "analytic, naive-analytic or mixed-analytic. DYNAMIX_ANALYTIC_SUMMARY selects mode or mean.")
    parser.add_argument("--target", type=str, help="Target series (e.g. TS_1). If omitted, runs batch.")
    parser.add_argument("--horizon", type=int, default=int(getattr(C, "FH", 1)))
    parser.add_argument("--window", type=int, default=None, help="Row-based training window.")
    parser.add_argument("--no-window", action="store_true", help="Force full history.")

    parser.add_argument("--list-models", action="store_true", help="List selectable model names.")
    args = parser.parse_args()
    if args.list_models:
        print(", ".join(include_registry_extensions(LEGACY_MODELS) + NAIVE_MODELS + ANALYTIC_MODELS))
        return
    eff_win = resolve_effective_training_window(args.window, args.no_window)

    if args.horizon <= 0:
        log.error("Horizon must be >= 1")
        return

    try:
        _arr, _idx, ts_df = DU.load_lottery_data()
    except Exception as e:
        if set(ACTIVE_MODELS).intersection(NAIVE_MODELS + ANALYTIC_MODELS):
            parser.exit(1, f"Data load error: {e}\n")
        log.error(f"Data load error: {e}")
        return

    if args.target:
        if args.target not in ts_df.columns:
            log.error(f"Target {args.target} not in data.")
            return
        run_single_mode(ts_df, args.target, args.horizon, eff_win)
    else:
        run_batch_mode(ts_df, args.horizon, eff_win)


if __name__ == "__main__":
    main()
