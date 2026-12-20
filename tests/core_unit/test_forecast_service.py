import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from dynamix import families
from dynamix.forecast_service import ForecastRows, prepare_forecast_rows, run_forecasts
from tests._builders import FakeFamily


class ForecastServiceTests(unittest.TestCase):
    def test_registered_family_returns_display_rows_and_events(self):
        family = FakeFamily(name="demo", values=(-3.25, 80.5))
        history = pd.DataFrame({"TS_1": [2, 4], "TS_2": [20, 40]})
        events = []
        with patch.object(families, "REGISTRY", [FakeFamily(name="other"), family]):
            result = run_forecasts(history, ["TS_1", "TS_2"], 2, target="TS_1",
                                   selected=["demo"], event_mode=True, emit=events.append)
        self.assertEqual(result, ForecastRows(["TS_1", "TS_2"], [["demo", 1, "-"]], "EventID=1"))
        self.assertEqual(events, [
            ("status", "Running demo forecast (1/1)..."),
            ("log", "Starting demo forecast for TS_1, fh=2\n"),
            ("log", "demo forecast completed.\n"),
        ])

    def test_prepare_rows_keeps_preferred_order_and_preserves_input(self):
        raw = {
            "TFT": {"TS_1": float("nan")},
            "PCE": {"TS_2": 72.5},
            "DynaMix": {"TS_1": -3.25, "TS_2": 4.5},
            "extension": {"TS_1": 8.5},
        }
        result = prepare_forecast_rows(["TS_1", "TS_2"], raw, {"TFT": "later", "PCE": "future"})
        self.assertEqual(result, ForecastRows(
            ["TS_1", "TS_2"], [["DynaMix", 1, 5], ["PCE", "-", 50], ["TFT", "-", "-"], ["extension", 9, "-"]],
            "future",
        ))
        self.assertEqual((raw["PCE"]["TS_2"], raw["DynaMix"]["TS_1"]), (72.5, -3.25))
        self.assertEqual(prepare_forecast_rows(["TS_1"], {}, {}), ForecastRows(["TS_1"], [], None))

    def test_pce_keeps_native_date_when_artifact_export_fails(self):
        family = families.PceFamily()
        history = pd.DataFrame({"TS_1": [2, 4]})
        future = pd.DataFrame({"PCE_Pred": [8.25]}, index=pd.to_datetime(["2026-03-06"]))
        events = []
        export = Mock(side_effect=OSError("synthetic export failure"))

        def execute(frame, target, horizon, *, progress_callback):
            progress_callback(1, horizon)
            return families.NativeForecast(future, "PCE_Pred")

        with (
            patch.object(families, "REGISTRY", [family]),
            patch.object(families.C, "PCE_ENABLED", True),
            patch.object(family, "forecast_native", side_effect=execute),
            self.assertLogs("dynamix.forecast_service", level="ERROR"),
        ):
            result = run_forecasts(history, ["TS_1"], 1, target="TS_1", selected=["pce"],
                                   event_mode=False, emit=events.append, export_pce=export)
        export.assert_called_once_with(history_df=history, forecast_df=future, target_col="TS_1", model_label="PCE-NARX")
        self.assertIn(("progress_model", "PCE-NARX", 1, 1, 1, 1), events)
        self.assertTrue(any(event[1].startswith("Error while exporting PCE-NARX results:") for event in events))
        self.assertEqual(events[-1], ("log", "PCE-NARX forecast completed.\n"))
        self.assertEqual(result, ForecastRows(["TS_1"], [["PCE", 8]], "2026-03-06T00:00:00"))

    def test_disabled_families_emit_nothing_and_missing_wrappers_emit_only_skip(self):
        requested = ["dynamix", "pce", "darts"]
        missing = "dynamix_core not available. Skipping DynaMix forecast.\n"
        events = []
        dynamix, pce, darts = families.DynamixFamily(), families.PceFamily(), families.DartsFamily()
        with (
            patch.object(families, "REGISTRY", [dynamix, pce, darts]),
            patch.object(families.C, "PCE_ENABLED", False),
            patch.object(families.C, "DARTS_ENABLED", False),
            patch.object(dynamix, "forecast_native") as forecast_dynamix,
            patch.object(pce, "forecast_native") as forecast_pce,
            patch.object(darts, "forecast_native") as forecast_darts,
        ):
            result = run_forecasts(pd.DataFrame({"TS_1": [2, 4]}), ["TS_1"], 1,
                                   target="TS_1", selected=requested, event_mode=True,
                                   emit=events.append, unavailable_wrappers={"dynamix": missing})
        forecast_dynamix.assert_not_called()
        forecast_pce.assert_not_called()
        forecast_darts.assert_not_called()
        self.assertEqual(result, ForecastRows(["TS_1"], [], None))
        self.assertEqual(events, [
            ("status", "Running DynaMix forecast (1/3)..."),
            ("log", "Starting DynaMix forecast for TS_1, fh=1\n"),
            ("log", missing),
        ])

    def test_pce_empty_and_missing_column_results_have_distinct_events(self):
        pce = families.PceFamily()
        history = pd.DataFrame({"TS_1": [2, 4]})
        for frame, last_message in (
            (None, "PCE-NARX: No forecast produced.\n"),
            (pd.DataFrame(columns=["PCE_Pred"]), "PCE-NARX: No forecast produced.\n"),
            (pd.DataFrame({"other": [5]}), "PCE-NARX forecast completed.\n"),
        ):
            events = []
            with (
                self.subTest(frame=frame),
                patch.object(families, "REGISTRY", [pce]),
                patch.object(families.C, "PCE_ENABLED", True),
                patch.object(pce, "forecast_native", return_value=families.NativeForecast(frame, "PCE_Pred")),
            ):
                result = run_forecasts(history, ["TS_1"], 1, target="TS_1",
                                       selected=["pce"], event_mode=True, emit=events.append)
            self.assertEqual(result, ForecastRows(["TS_1"], [], None))
            self.assertEqual(events, [
                ("status", "Running PCE-NARX forecast (1/1)..."),
                ("log", "Starting PCE-NARX forecast for TS_1, fh=1\n"),
                ("log", last_message),
            ])

    def test_native_labels_keep_step_and_calendar_format_and_ignore_empty_label(self):
        dynamix, pce = families.DynamixFamily(), families.PceFamily()
        history = pd.DataFrame({"TS_1": [2, 4]})
        for index, event_mode, label in (
            (pd.Index([5], name="forecast_step"), True, "Step=5"),
            (pd.DatetimeIndex(["2026-03-06"]), False, "06/03/2026"),
            (pd.Index([""]), True, "21"),
        ):
            target_frame = pd.DataFrame({"TS_1": [5.0]}, index=index)
            pce_frame = pd.DataFrame({"PCE_Pred": [7.0]}, index=[21])
            with (
                self.subTest(index=index),
                patch.object(families, "REGISTRY", [dynamix, pce]),
                patch.object(families.C, "PCE_ENABLED", True),
                patch.object(families.C, "DATE_FORMAT", "%d/%m/%Y"),
                patch.object(dynamix, "forecast_native", return_value=families.NativeForecast(target_frame, "TS_1")),
                patch.object(pce, "forecast_native", return_value=families.NativeForecast(pce_frame, "PCE_Pred")),
            ):
                result = run_forecasts(history, ["TS_1"], 1, target="TS_1", selected=["dynamix", "pce"],
                                       event_mode=event_mode, emit=lambda event: None)
            self.assertEqual(result, ForecastRows(["TS_1"], [["DynaMix", 5], ["PCE", 7]], label))

    def test_service_import_and_dispatch_without_tk(self):
        script = """
import importlib.abc
import sys

class BlockTk(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"tkinter", "_tkinter"}:
            raise RuntimeError(f"Unexpected Tk import: {fullname}")

sys.meta_path.insert(0, BlockTk())
import pandas as pd
from dynamix import families
from dynamix.forecast_service import run_forecasts
from tests._builders import FakeFamily
families.REGISTRY.append(FakeFamily(name="demo"))
result = run_forecasts(pd.DataFrame({"TS_1": [2, 4]}), ["TS_1"], 1, target="TS_1",
                       selected=["demo"], event_mode=True, emit=lambda event: None)
assert result.rows == [["demo", 5]], result
"""
        checkout = Path(__file__).resolve().parents[2]
        child = subprocess.run(
            [sys.executable, "-c", script], cwd=checkout, capture_output=True, text=True, timeout=60, check=False,
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout)))),
        )
        self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
