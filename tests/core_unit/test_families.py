import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

from dynamix import families
from tests._builders import FakeFamily


class ForecastFamilyTests(unittest.TestCase):
    def setUp(self):
        self.history = pd.DataFrame(
            {"TS_1": [2, 4], "TS_2": [14, 17]}, index=pd.Index([108, 110], name="event")
        )
        self.native = pd.DataFrame(
            {"TS_1": [-2.5, 76.25], "TS_2": [13.25, 16.75]},
            index=pd.to_datetime(["2026-01-03", "2026-01-10"]),
        )

    def assert_normalized(self, result):
        expected = pd.DataFrame({"forecast": [-2.5, 76.25]}, index=pd.RangeIndex(1, 3))
        pd.testing.assert_frame_equal(result, expected)

    def test_dynamix_preserves_multivariate_frame_and_progress_callback(self):
        core = SimpleNamespace(
            HAS_TORCH=True, _DYNAMIX_AVAILABLE=True, _import_dynamix=Mock(),
            run_dynamix_forecast=Mock(return_value={
                "forecast_df": self.native, "html_path": Path("plot.html"), "csv_path": Path("data.csv")
            }),
        )
        adapter = families.DynamixFamily()
        callback = Mock()
        with patch.object(families, "import_module", return_value=core):
            self.assert_normalized(adapter.forecast(self.history, "TS_1", 2))
            core._import_dynamix.assert_called_once_with()
            core.run_dynamix_forecast.assert_called_once_with(
                ts_df=self.history, target_col="TS_1", forecast_horizon=2
            )
            result = adapter.forecast_native(self.history, "TS_1", 2, progress_callback=callback)
        self.assertIs(result.frame, self.native)
        self.assertEqual((result.html_path, result.csv_path), (Path("plot.html"), Path("data.csv")))
        core.run_dynamix_forecast.assert_called_with(
            ts_df=self.history, target_col="TS_1", forecast_horizon=2, progress_callback=callback
        )

    def test_pce_selects_prediction_column_and_forwards_callback(self):
        native = self.native.rename(columns={"TS_1": "PCE_Pred"})
        core = SimpleNamespace(
            _import_dependencies=Mock(return_value=(object(), None, object())),
            predict_pce_narx=Mock(return_value=native),
        )
        callback = Mock()
        adapter = families.PceFamily()
        with patch.object(families, "import_module", return_value=core):
            self.assert_normalized(adapter.forecast(self.history, "TS_1", 2))
            core.predict_pce_narx.assert_called_once_with(
                data=self.history, target_col="TS_1", forecast_horizon=2
            )
            result = adapter.forecast_native(self.history, "TS_1", 2, progress_callback=callback)
        self.assertIs(result.frame, native)
        core.predict_pce_narx.assert_called_with(
            data=self.history, target_col="TS_1", forecast_horizon=2, progress_callback=callback
        )

    def test_darts_forwards_configured_and_explicit_variants(self):
        core = SimpleNamespace(
            HAS_DARTS=True, run_darts_forecast=Mock(return_value={"forecast_df": self.native})
        )
        adapter = families.DartsFamily()
        with (
            patch.object(families, "import_module", return_value=core),
            patch.object(families.C, "DARTS_MODEL_TYPE", "TFT"),
        ):
            self.assert_normalized(adapter.forecast(self.history, "TS_1", 2))
            core.run_darts_forecast.assert_called_once_with(
                ts_df=self.history, target_col="TS_1", forecast_horizon=2, model_type="TFT"
            )
            result = adapter.forecast_native(self.history, "TS_1", 2, model_type="GRU")
        self.assertIs(result.frame, self.native)
        core.run_darts_forecast.assert_called_with(
            ts_df=self.history, target_col="TS_1", forecast_horizon=2, model_type="GRU"
        )

    def test_missing_backends_with_importable_wrappers(self):
        cases = (
            (families.DynamixFamily(), SimpleNamespace(HAS_TORCH=False)),
            (
                families.DynamixFamily(),
                SimpleNamespace(HAS_TORCH=True, _DYNAMIX_AVAILABLE=False, _import_dynamix=Mock()),
            ),
            (families.PceFamily(), SimpleNamespace(_import_dependencies=lambda: (None, None, None))),
            (families.PceFamily(), SimpleNamespace(_import_dependencies=lambda: (None, None, object()))),
            (families.PceFamily(), SimpleNamespace(_import_dependencies=lambda: (object(), None, None))),
            (families.DartsFamily(), SimpleNamespace(HAS_DARTS=False)),
        )
        for adapter, core in cases:
            with self.subTest(adapter=adapter.name), patch.object(families, "import_module", return_value=core):
                self.assertFalse(adapter.is_available())
                self.assertIsNone(adapter.forecast(self.history, "TS_1", 2))

    def test_wrapper_import_failure_is_fail_soft(self):
        with (
            patch.object(families, "import_module", side_effect=ImportError("wrapper absent")),
            self.assertLogs(families.log, level="WARNING") as messages,
        ):
            self.assertEqual(families.available_families(), [])
        self.assertEqual(len(messages.records), 3)

    def test_native_library_errors_do_not_remove_healthy_families(self):
        cores = {
            ".dynamix_core": SimpleNamespace(HAS_TORCH=True, _DYNAMIX_AVAILABLE=True, _import_dynamix=Mock()),
            ".pce_narx": SimpleNamespace(_import_dependencies=lambda: (object(), None, object())),
            ".darts_core": SimpleNamespace(HAS_DARTS=True),
        }
        cases = {
            "darts": {**cores, ".darts_core": OSError("broken wrapper")},
            "pce": {**cores, ".pce_narx": SimpleNamespace(
                _import_dependencies=Mock(side_effect=OSError("broken dependency"))
            )},
        }
        for failing_name, modules in cases.items():
            def load(name, _package):
                result = modules[name]
                if isinstance(result, OSError):
                    raise result
                return result

            with (
                self.subTest(family=failing_name),
                patch.object(families, "import_module", side_effect=load),
                self.assertLogs(families.log, level="WARNING") as messages,
            ):
                names = [family.name for family in families.available_families()]
                self.assertEqual(names, [name for name in ("dynamix", "pce", "darts") if name != failing_name])
                self.assertEqual(len(messages.records), 1)
                self.assertIn(f"family {failing_name} is unavailable: OSError('broken ", messages.output[0])

    def test_interrupt_and_exit_escape_probes(self):
        for error in (KeyboardInterrupt, SystemExit):
            with patch.object(families, "import_module", side_effect=error), self.assertRaises(error):
                families.available_families()

    def test_optional_registry_entries_and_fake_contract(self):
        self.assertEqual([family.name for family in families.REGISTRY], ["dynamix", "pce", "darts"])
        fake = FakeFamily(values=(-2.5, 76.25))
        with patch.object(families, "REGISTRY", [FakeFamily(available=False), fake]):
            self.assertEqual(families.available_families(), [fake])
        self.assert_normalized(fake.forecast(self.history, "TS_1", 2))

    def test_empty_or_incomplete_native_frames_do_not_create_forecasts(self):
        adapter = families.DartsFamily()
        for frame in (None, self.native.iloc[:0], self.native.iloc[:1], self.native[["TS_2"]]):
            core = SimpleNamespace(HAS_DARTS=True, run_darts_forecast=lambda **_: {"forecast_df": frame})
            with self.subTest(frame=frame), patch.object(families, "import_module", return_value=core):
                self.assertIsNone(adapter.forecast(self.history, "TS_1", 2))
