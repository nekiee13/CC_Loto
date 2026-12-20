"""Adapters for the optional forecast model families."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
import logging
from pathlib import Path
from types import ModuleType
from typing import Protocol

import pandas as pd

from . import constants as C

log = logging.getLogger(__name__)


class ForecastFamily(Protocol):
    name: str

    def is_available(self) -> bool: ...

    def forecast(
        self, history: pd.DataFrame, ts: str, horizon: int
    ) -> pd.DataFrame | None:
        """Return unclamped floats under 'forecast', with steps indexed 1..horizon."""
        ...


@dataclass(frozen=True)
class NativeForecast:
    """Preserve labels, additional series and output paths from a single core call."""

    frame: pd.DataFrame | None
    value_column: str
    html_path: Path | None = None
    csv_path: Path | None = None


class _CoreFamily(ABC):
    name: str
    _module: str

    def is_available(self) -> bool:
        try:
            return self._backend_available(import_module(self._module, __package__))
        except Exception as error:
            log.warning("Forecast family %s is unavailable: %r", self.name, error)
            return False

    @abstractmethod
    def _backend_available(self, core: ModuleType) -> bool: ...

    @abstractmethod
    def forecast_native(
        self, history: pd.DataFrame, ts: str, horizon: int
    ) -> NativeForecast: ...

    def forecast(
        self, history: pd.DataFrame, ts: str, horizon: int
    ) -> pd.DataFrame | None:
        if not self.is_available():
            return None
        result = self.forecast_native(history, ts, horizon)
        frame = result.frame
        if frame is None or frame.empty or len(frame) != horizon or result.value_column not in frame:
            return None
        values = frame[result.value_column].to_numpy(dtype=float)
        return pd.DataFrame({"forecast": values}, index=pd.RangeIndex(1, horizon + 1))


def _unpack_core_result(result: object, target: str) -> NativeForecast:
    if not isinstance(result, dict):
        return NativeForecast(None, target)
    frame = result.get("forecast_df")
    return NativeForecast(
        frame if isinstance(frame, pd.DataFrame) else None,
        target,
        result.get("html_path"),
        result.get("csv_path"),
    )


class DynamixFamily(_CoreFamily):
    name = "dynamix"
    _module = ".dynamix_core"

    def _backend_available(self, core: ModuleType) -> bool:
        if not core.HAS_TORCH:
            return False
        core._import_dynamix()
        return bool(core._DYNAMIX_AVAILABLE)

    def forecast_native(
        self, history: pd.DataFrame, ts: str, horizon: int, *,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> NativeForecast:
        core = import_module(self._module, __package__)
        options = {} if progress_callback is None else {"progress_callback": progress_callback}
        result = core.run_dynamix_forecast(
            ts_df=history, target_col=ts, forecast_horizon=horizon, **options
        )
        return _unpack_core_result(result, ts)


class PceFamily(_CoreFamily):
    name = "pce"
    _module = ".pce_narx"

    def _backend_available(self, core: ModuleType) -> bool:
        chaospy, _, lasso_cv = core._import_dependencies()
        return chaospy is not None and lasso_cv is not None

    def forecast_native(
        self, history: pd.DataFrame, ts: str, horizon: int, *,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> NativeForecast:
        core = import_module(self._module, __package__)
        options = {} if progress_callback is None else {"progress_callback": progress_callback}
        frame = core.predict_pce_narx(
            data=history, target_col=ts, forecast_horizon=horizon, **options
        )
        return NativeForecast(frame, "PCE_Pred")


class DartsFamily(_CoreFamily):
    name = "darts"
    _module = ".darts_core"

    def _backend_available(self, core: ModuleType) -> bool:
        return bool(core.HAS_DARTS)

    def forecast_native(
        self, history: pd.DataFrame, ts: str, horizon: int, *, model_type: str | None = None,
    ) -> NativeForecast:
        core = import_module(self._module, __package__)
        if model_type is None:
            model_type = str(getattr(C, "DARTS_MODEL_TYPE", "NBEATS"))
        result = core.run_darts_forecast(
            ts_df=history, target_col=ts, forecast_horizon=horizon, model_type=model_type
        )
        return _unpack_core_result(result, ts)


REGISTRY: list[ForecastFamily] = [DynamixFamily(), PceFamily(), DartsFamily()]


def available_families() -> list[ForecastFamily]:
    return [family for family in REGISTRY if family.is_available()]
