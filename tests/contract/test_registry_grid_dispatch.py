"""Verify that the grid accepts a registered family through its normal entry point."""

import os
from pathlib import Path
import subprocess
import sys
import unittest


class RegistryGridDispatch(unittest.TestCase):
    def run_grid(self, source, mode, *args):
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, DYNAMIX_MODELS=mode,
                   PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))
        result = subprocess.run(
            [sys.executable, "-c", source, *args], cwd=checkout, env=env,
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_registered_family_is_collected_and_exported(self):
        source = """
import sys
from types import ModuleType
import pandas as pd
from dynamix.families import REGISTRY
from tests._builders import FakeFamily

for name in ("dynamix_core", "pce_narx", "darts_core"):
    qualified = f"dynamix.{name}"
    sys.modules[qualified] = ModuleType(qualified)
REGISTRY.append(FakeFamily(name="fake-grid", values=(80.5,)))
REGISTRY.append(FakeFamily(name="unavailable-grid", available=False))

from dynamix import candidate_grid as grid, constants as C
C.STATS_ENABLE_DYNAMIX = C.STATS_ENABLE_PCE = C.STATS_ENABLE_DARTS = False
grid.TS_LIST = ["TS_1"]
frame = pd.DataFrame({"TS_1": [21, 33]}, index=pd.Index([100, 103], name="event_id"))
forecasts, errors = grid.collect_model_forecasts_for_step(frame, None)
rows = grid.build_candidate_grid_rows(
    run_id="synthetic", export_mode="incremental", model_forecasts=forecasts,
    true_row=frame.iloc[0], dataset_index=104, step_num=1, step_date=104, effective_window=2,
)
if sys.argv[1] == "legacy":
    assert tuple(forecasts)[-2:] == ("fake-grid", "unavailable-grid"), forecasts
    assert forecasts["fake-grid"] == {"TS_1": 80.5}, forecasts
    assert forecasts["unavailable-grid"] == {}, forecasts
    assert [(row["model"], row["pred"]) for row in rows] == [("fake-grid", 80.5)] * 7, rows
else:
    assert tuple(forecasts) == ("naive-last",), forecasts
    assert {row["model"] for row in rows} == {"naive-last"}, rows
assert not errors, errors
"""
        for mode in ("legacy", "naive-last"):
            with self.subTest(mode=mode):
                self.run_grid(source, mode, mode)

    def test_missing_wrapper_and_backend_preserve_grid_warnings(self):
        source = """
import importlib.abc
import sys
import pandas as pd

class BlockImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"torch", "chaospy", "darts"} or fullname == sys.argv[1]:
            raise ModuleNotFoundError(f"fixture blocked {fullname}", name=fullname)

sys.meta_path.insert(0, BlockImports())
from dynamix import candidate_grid as grid, constants
constants.EXPORT_ENABLED = False
grid.TS_LIST = ["TS_1"]
history = pd.DataFrame({"TS_1": [2, 4]}, index=pd.Index([100, 103], name="event_id"))
forecasts, errors = grid.collect_model_forecasts_for_step(history, None)
assert tuple(forecasts) == ("DynaMix", "PCE", "GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")
assert not any(forecasts.values()), forecasts
assert not errors, errors
"""
        wrapper = self.run_grid(source, "legacy", "dynamix.darts_core").stderr
        backend = self.run_grid(source, "legacy", "darts").stderr
        self.assertEqual(wrapper.count("Darts models disabled: ImportError("), 1)
        self.assertNotIn("Darts is not available.", wrapper)
        self.assertEqual(backend.count("Darts is not available. Import error: ModuleNotFoundError("), 6)
        self.assertNotIn("Darts models disabled:", backend)
        for stderr in (wrapper, backend):
            self.assertEqual(stderr.count("PyTorch is not installed. DynaMix forecasting is disabled."), 1)
            self.assertEqual(stderr.count("Optional dependency 'chaospy' is not installed."), 1)
