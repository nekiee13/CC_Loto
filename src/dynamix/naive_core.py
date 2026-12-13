"""Opt-in persistence and empirical-frequency forecasts for individual draw positions."""
from __future__ import annotations

import hashlib
import os

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np


NAIVE_MODELS = ("naive-last", "naive-freq")
ANALYTIC_MODELS = ("analytic-mode", "analytic-mean")
LEGACY_MODELS = ("DynaMix", "PCE", "GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")


def selected_models() -> tuple[str, ...]:
    """Resolve the same explicit process configuration in the CLI and spawned workers."""
    mode = os.environ.get("DYNAMIX_MODELS", "legacy")
    if mode in ("analytic", "naive-analytic", "mixed-analytic"):
        summary = os.environ.get("DYNAMIX_ANALYTIC_SUMMARY", "mode")
        model = f"analytic-{summary}"
        if model not in ANALYTIC_MODELS:
            raise ValueError("DYNAMIX_ANALYTIC_SUMMARY must be mode or mean")
        existing = {"analytic": (), "naive-analytic": NAIVE_MODELS,
                    "mixed-analytic": LEGACY_MODELS + NAIVE_MODELS}
        return (*existing[mode], model)
    selections = {
        "legacy": LEGACY_MODELS,
        "mixed": LEGACY_MODELS + NAIVE_MODELS,
        "naive": NAIVE_MODELS,
        "naive-last": ("naive-last",),
        "naive-freq": ("naive-freq",),
    }
    if mode not in selections:
        raise ValueError(f"Unknown DYNAMIX_MODELS={mode!r}; choose from {', '.join(selections)}")
    return selections[mode]


def naive_seed() -> int:
    return int(os.environ.get("DYNAMIX_NAIVE_SEED", "42"))


def predict(model: str, series: str, history, horizon: int, seed: int) -> np.ndarray:
    import numpy as np

    if model in ANALYTIC_MODELS:
        from dynamix.order_stats import mean, mode

        columns = tuple(f"TS_{i}" for i in range(1, 8))
        if series not in columns or horizon < 1:
            raise ValueError("Expected TS_1..TS_7 and a positive horizon")
        pos = columns.index(series) + 1
        params = (pos, 50, 5) if pos <= 5 else (pos - 5, 12, 2)
        point = mode(*params) if model == "analytic-mode" else mean(*params)
        return np.full(horizon, point)

    values = np.asarray(history, dtype="<f8")
    if values.ndim != 1 or not values.size or not np.isfinite(values).all() or horizon < 1:
        raise ValueError("Expected finite nonempty series and a positive horizon")
    if model == "naive-last":
        return np.full(horizon, values[-1])
    if model != "naive-freq":
        raise ValueError(f"Unknown naive model {model!r}")
    key = hashlib.sha256(f"{seed}/{series}/".encode("utf-8") + values.tobytes()).digest()
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(key, "little")))
    return rng.choice(values, size=horizon, replace=True)
