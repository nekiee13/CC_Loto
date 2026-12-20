"""Execute a selected forecast panel and prepare display rows without Tk."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import logging
import traceback
from typing import Any

import pandas as pd

from . import constants as C
from .entrypoints.gui_table import forecast_row
from .families import DartsFamily, DynamixFamily, NativeForecast, PceFamily
from .family_dispatch import DARTS_MODEL_TYPES, ForecastModel, registry_models


_LOG = logging.getLogger(__name__)
ExportForecast = Callable[..., tuple[object, object]]


@dataclass(frozen=True)
class ForecastRows:
    columns: list[str]
    rows: list[list[Any]]
    first_label: str | None


def forecast_wrapper_availability() -> tuple[bool, bool]:
    """Check wrappers in the desktop startup order before configuring its controls."""
    from . import pce_narx  # noqa: F401 - required wrapper at desktop startup

    try:
        from . import dynamix_core  # noqa: F401 - wrapper probe
    except Exception:
        dynamix_available = False
    else:
        dynamix_available = True
    try:
        from . import darts_core  # noqa: F401 - wrapper probe
    except Exception:
        darts_available = False
    else:
        darts_available = True
    return dynamix_available, darts_available


def _format_forecast_index_label(idx0: Any, index_name: str, event_mode: bool) -> str:
    if event_mode:
        try:
            value = str(idx0)
        except Exception:
            value = "N/A"
        name = index_name.lower()
        if "forecast" in name and "step" in name:
            return f"Step={value}"
        if value.isdigit():
            return f"EventID={value}"
        return value

    try:
        return idx0.strftime(getattr(C, "DATE_FORMAT", "%d/%m/%Y"))
    except Exception:
        return _native_index_label(idx0) or "N/A"


def _native_index_label(index: Any) -> str | None:
    try:
        return index.isoformat() if hasattr(index, "isoformat") else str(index)
    except Exception:
        return None


def _first_step(
    result: NativeForecast, columns: Sequence[str], target: str, event_mode: bool, pce: bool,
) -> tuple[dict[str, float] | None, str | None]:
    frame = result.frame
    if frame is None or frame.empty:
        return None, None

    values = {}
    source_columns = {target: result.value_column} if pce or result.value_column == "forecast" else {
        column: column for column in columns
    }
    for column, source in source_columns.items():
        if source in frame:
            try:
                values[column] = float(frame[source].iloc[0])
            except Exception:
                pass

    idx0 = frame.index[0]
    if pce:
        return values or None, _native_index_label(idx0)
    index_name = frame.index.name
    return values, _format_forecast_index_label(idx0, str(index_name) if index_name is not None else "", event_mode)


def prepare_forecast_rows(
    columns: Sequence[str], predictions: Mapping[str, Mapping[str, float]], labels: Mapping[str, str],
) -> ForecastRows:
    """Render the original forecast order with raw values clamped only in the display row."""
    preferred_order = ("DynaMix", "PCE", *DARTS_MODEL_TYPES)
    ordered = [model for model in preferred_order if model in predictions]
    ordered.extend(model for model in predictions if model not in preferred_order)
    rows = [forecast_row(model, predictions[model], columns) for model in ordered]
    first_label = next((labels[model] for model in ordered if model in labels), None)
    return ForecastRows(list(columns), rows, first_label)


def _model_title(model: ForecastModel) -> str:
    if isinstance(model.family, PceFamily):
        return "PCE-NARX"
    if model.architecture is not None:
        return f"Darts-{model.name}"
    return model.name


def _saved_outputs(title: str, result: NativeForecast) -> str | None:
    paths = (("HTML", result.html_path), ("CSV ", result.csv_path))
    lines = [f"  {label}: {path}\n" for label, path in paths if path]
    if not lines:
        return None
    return f"{title} outputs saved:\n" + "".join(lines)


def _export_pce(
    export: ExportForecast, history: pd.DataFrame, frame: pd.DataFrame, target: str,
    emit: Callable[[tuple], None], logger: logging.Logger,
) -> None:
    try:
        html_path, csv_path = export(
            history_df=history, forecast_df=frame, target_col=target, model_label="PCE-NARX",
        )
        emit(("log", f"PCE-NARX outputs saved:\n  HTML: {html_path}\n  CSV : {csv_path}\n"))
    except Exception:
        error = traceback.format_exc()
        logger.error("Error exporting PCE-NARX:\n%s", error)
        emit(("log", f"Error while exporting PCE-NARX results:\n{error}\n"))


def _execute_model(
    model: ForecastModel, history: pd.DataFrame, target: str, horizon: int,
    progress: Callable[[int, int], None],
) -> NativeForecast:
    if isinstance(model.family, (DynamixFamily, PceFamily)):
        return model.family.forecast_native(history, target, horizon, progress_callback=progress)
    if model.architecture is not None:
        progress(0, horizon)
    return model.run(history, target, horizon)


def _progress_callback(
    emit: Callable[[tuple], None], label: str, index: int, total: int,
) -> Callable[[int, int], None]:
    def report(step: int, count: int) -> None:
        emit(("progress_model", label, step, count, index, total))
    return report


def run_forecasts(
    history: pd.DataFrame, columns: Sequence[str], horizon: int, *, target: str,
    selected: Sequence[str], event_mode: bool, emit: Callable[[tuple], None],
    unavailable_wrappers: Mapping[str, str] | None = None,
    export_pce: ExportForecast | None = None, logger: logging.Logger = _LOG,
) -> ForecastRows:
    """Run configured registry families, stream progress, and return prepared rows."""
    architecture = str(getattr(C, "DARTS_MODEL_TYPE", "NBEATS"))
    disabled = {
        "pce": not bool(getattr(C, "PCE_ENABLED", True)),
        "darts": not bool(getattr(C, "DARTS_ENABLED", True)),
    }
    models = (model for model in registry_models((architecture,))
              if model.family.name in selected and not disabled.get(model.family.name))
    predictions: dict[str, dict[str, float]] = {}
    labels: dict[str, str] = {}
    missing = unavailable_wrappers or {}
    for index, model in enumerate(models, start=1):
        title = _model_title(model)
        emit(("status", f"Running {title} forecast ({index}/{len(selected)})..."))
        emit(("log", f"Starting {title} forecast for {target}, fh={horizon}\n"))
        if model.family.name in missing:
            emit(("log", missing[model.family.name]))
            continue

        pce = isinstance(model.family, PceFamily)
        progress = _progress_callback(emit, title if pce else model.name, index, len(selected))
        try:
            result = _execute_model(model, history, target, horizon, progress)
            frame = result.frame
            if pce and (frame is None or frame.empty):
                emit(("log", "PCE-NARX: No forecast produced.\n"))
                continue
            values, label = _first_step(result, columns, target, event_mode, pce)
            if values is not None:
                predictions[model.name] = values
            if pce and export_pce is not None and frame is not None:
                _export_pce(export_pce, history, frame, target, emit, logger)
            if label is not None and (pce or label):
                labels[model.name] = label
            if message := _saved_outputs(title, result):
                emit(("log", message))
            if model.architecture is not None:
                progress(horizon, horizon)
            emit(("log", f"{title} forecast completed.\n"))
        except Exception:
            error = traceback.format_exc()
            error_label = "Darts" if isinstance(model.family, DartsFamily) else title
            logger.error("Error in %s forecast:\n%s", error_label, error)
            emit(("log", f"Error during {error_label} forecast:\n{error}\n"))
    return prepare_forecast_rows(columns, predictions, labels)
