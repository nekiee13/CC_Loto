"""Expand forecast families into the model identities used by callers.

Register extensions during import of dynamix.families. Windows spawn imports
that module afresh, so workers cannot see registrations made only in the parent.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from logging import Logger
from types import ModuleType

import pandas as pd

from . import families
from .families import DartsFamily, DynamixFamily, ForecastFamily, NativeForecast, PceFamily
from .naive_core import ANALYTIC_MODELS, LEGACY_MODELS, NAIVE_MODELS


DARTS_MODEL_TYPES = ("GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")
_LEGACY_FAMILIES = (DynamixFamily, PceFamily, DartsFamily)
_RESERVED_NAMES = frozenset(LEGACY_MODELS + NAIVE_MODELS + ANALYTIC_MODELS)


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


def _expand_models(darts_architectures: tuple[str, ...]) -> Iterator[ForecastModel]:
    for family in families.REGISTRY:
        if isinstance(family, DartsFamily):
            yield from (ForecastModel(name, family, name) for name in darts_architectures)
        elif isinstance(family, DynamixFamily):
            yield ForecastModel("DynaMix", family)
        elif isinstance(family, PceFamily):
            yield ForecastModel("PCE", family)
        else:
            yield ForecastModel(family.name, family)


def registry_models(darts_architectures: tuple[str, ...] = DARTS_MODEL_TYPES) -> Iterator[ForecastModel]:
    models = tuple(_expand_models(darts_architectures))
    seen = set()
    for model in models:
        is_extension = not isinstance(model.family, _LEGACY_FAMILIES)
        if model.name in seen or (is_extension and model.name in _RESERVED_NAMES):
            raise ValueError(f"Duplicate forecast model name: {model.name!r}")
        seen.add(model.name)
    return iter(models)


def include_registry_extensions(selection: tuple[str, ...]) -> tuple[str, ...]:
    """Include new families when the process requests the legacy learned-model panel."""
    if "DynaMix" not in selection:
        return selection
    extensions = (model.name for model in registry_models() if not isinstance(model.family, _LEGACY_FAMILIES))
    return (*selection, *extensions)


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
