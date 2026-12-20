"""Expand forecast families into the model identities used by callers."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from logging import Logger
from types import ModuleType

import pandas as pd

from . import families
from .families import DartsFamily, DynamixFamily, ForecastFamily, NativeForecast, PceFamily


DARTS_MODEL_TYPES = ("GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")
_LEGACY_FAMILIES = (DynamixFamily, PceFamily, DartsFamily)


@dataclass(frozen=True)
class ForecastModel:
    name: str
    family: ForecastFamily
    architecture: str | None = None

    def run(self, history: pd.DataFrame, target: str, horizon: int) -> NativeForecast:
        family = self.family
        if isinstance(family, DartsFamily):
            return family.forecast_native(history, target, horizon, model_type=self.architecture)
        if isinstance(family, (DynamixFamily, PceFamily)):
            return family.forecast_native(history, target, horizon)
        frame = family.forecast(history, target, horizon) if family.is_available() else None
        return NativeForecast(frame, "forecast")


def registry_models(darts_architectures: tuple[str, ...] = DARTS_MODEL_TYPES) -> Iterator[ForecastModel]:
    for family in families.REGISTRY:
        if isinstance(family, DartsFamily):
            yield from (ForecastModel(name, family, name) for name in darts_architectures)
        elif isinstance(family, DynamixFamily):
            yield ForecastModel("DynaMix", family)
        elif isinstance(family, PceFamily):
            yield ForecastModel("PCE", family)
        else:
            yield ForecastModel(family.name, family)


def include_registry_extensions(selection: tuple[str, ...]) -> tuple[str, ...]:
    """Include new families when the process requests the legacy learned-model panel."""
    if "DynaMix" not in selection:
        return selection
    return (*selection, *(family.name for family in families.REGISTRY
                          if not isinstance(family, _LEGACY_FAMILIES) and family.name not in selection))


def load_legacy_wrappers(logger: Logger | None = None) -> ModuleType | None:
    """Keep legacy import timing and distinguish a missing wrapper from a missing backend."""
    from . import dynamix_core, pce_narx  # noqa: F401 - wrappers have historical import-time diagnostics

    try:
        from . import darts_core
    except Exception as error:
        if logger is not None:
            logger.warning("Darts models disabled: %r", error)
        return None
    return darts_core
