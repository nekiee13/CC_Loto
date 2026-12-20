"""Verify that installed-style CLI dispatch can run a registered extension."""

import os
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from dynamix import families
from dynamix.family_dispatch import include_registry_extensions, registry_models
from dynamix.naive_core import LEGACY_MODELS
from tests._builders import FakeFamily


class RegistryCliDispatch(unittest.TestCase):
    def test_batch_dynamix_keeps_all_columns_when_it_raises_or_returns_no_values(self):
        import pandas as pd

        from dynamix import dynamix_core
        from dynamix.entrypoints import run_cli

        columns = [f"TS_{number}" for number in range(1, 8)]
        history = pd.DataFrame({column: [2, 4] for column in columns})
        for result, error in (
            (None, RuntimeError("synthetic DynaMix failure")),
            (None, None),
            ({"forecast_df": pd.DataFrame()}, None),
        ):
            output = StringIO()
            with (
                self.subTest(error=error, result_type=type(result)),
                patch.object(run_cli, "ACTIVE_MODELS", LEGACY_MODELS),
                patch.object(run_cli, "_set_runtime_window"),
                patch.object(run_cli.C, "TS_COLUMNS", columns),
                patch.object(run_cli.C, "DARTS_ENABLED", False),
                patch("dynamix.pce_narx.predict_pce_narx", return_value=None),
                patch.object(dynamix_core, "run_dynamix_forecast", return_value=result, side_effect=error),
                redirect_stdout(output),
            ):
                run_cli.run_batch_mode(history, 2, 0)
                rows = [[cell.strip() for cell in line.strip("|").split("|")]
                        for line in output.getvalue().splitlines() if line.startswith("|")]
                self.assertEqual(len(rows[0]), 9)
                self.assertEqual(rows[2], ["DynaMix", *(["N/A"] * 8)])

    def test_duplicates_are_refused_before_listing_or_dispatch(self):
        for names in (("TFT",), ("PCE",), ("naive-freq",), ("analytic-mean",), ("duplicate", "duplicate")):
            extensions = [FakeFamily(name=name) for name in names]
            with self.subTest(names=names), patch.object(families, "REGISTRY", [*families.REGISTRY, *extensions]):
                with self.assertRaisesRegex(ValueError, "Duplicate forecast model name"):
                    include_registry_extensions(LEGACY_MODELS)
                with self.assertRaisesRegex(ValueError, "Duplicate forecast model name"):
                    list(registry_models())

    def test_grid_skips_dynamix_on_empty_history_and_never_calls_unavailable_extension(self):
        source = """
import sys
from types import ModuleType
import pandas as pd
from dynamix.families import REGISTRY

def unexpected(**kwargs):
    raise AssertionError("DynaMix called on empty history")

for name in ("dynamix_core", "pce_narx", "darts_core"):
    qualified = f"dynamix.{name}"
    sys.modules[qualified] = ModuleType(qualified)
sys.modules["dynamix.dynamix_core"].run_dynamix_forecast = unexpected

class UnavailableFamily:
    name = "unavailable-cli"

    def is_available(self):
        return False

    def forecast(self, history, ts, horizon):
        raise AssertionError("unavailable extension was called")

REGISTRY.append(UnavailableFamily())
from dynamix import candidate_grid, constants
constants.STATS_ENABLE_PCE = constants.STATS_ENABLE_DARTS = False
target, forecasts, errors = candidate_grid._forecast_single_series(("TS_1", pd.DataFrame(columns=["TS_1"]), 1))
assert target == "TS_1"
assert forecasts == {}, forecasts
assert errors == [], errors
"""
        checkout = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [sys.executable, "-c", source], cwd=checkout, capture_output=True, text=True, timeout=60, check=False,
            env=dict(os.environ, DYNAMIX_MODELS="legacy",
                     PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout)))),
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_registered_family_is_listed_and_rendered(self):
        source = """
import sys
from types import ModuleType
import pandas as pd
from dynamix.families import REGISTRY
from tests._builders import FakeFamily

for name, entry in (("dynamix_core", "run_dynamix_forecast"), ("pce_narx", "predict_pce_narx"),
                    ("darts_core", "run_darts_forecast")):
    qualified = f"dynamix.{name}"
    module = ModuleType(qualified)
    setattr(module, entry, lambda **kwargs: None)
    sys.modules[qualified] = module
REGISTRY.append(FakeFamily(name="fake-cli", values=(80.5,)))

from dynamix.entrypoints import run_cli
run_cli.C.INDEX_MODE = "event"
run_cli.C.TS_COLUMNS = ["TS_1", "TS_2"]
frame = pd.DataFrame({"TS_1": [2, 4], "TS_2": [20, 40]})
run_cli.DU.load_lottery_data = lambda: (None, None, frame)
sys.argv = ["dynamix-cli", *sys.argv[1:]]
run_cli.main()
"""
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, DYNAMIX_MODELS="legacy",
                   PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))
        for args, row in (
            (["--list-models"], None),
            (["--target", "TS_1", "--horizon", "1"], ["fake-cli", "EventID=1", "50"]),
            (["--horizon", "1"], ["fake-cli", "EventID=1", "50", "50"]),
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [sys.executable, "-c", source, *args], cwd=checkout, env=env,
                    capture_output=True, text=True, timeout=60, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if row is None:
                    self.assertIn("TFT, fake-cli, naive-last", result.stdout)
                else:
                    displayed = [line for line in result.stdout.splitlines()
                                 if line.startswith("|") and line.split("|")[1].strip() == "fake-cli"]
                    self.assertEqual(len(displayed), 1, result.stdout)
                    self.assertEqual([cell.strip() for cell in displayed[0].strip("|").split("|")], row)
