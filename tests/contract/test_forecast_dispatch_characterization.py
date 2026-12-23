"""Lock caller behavior at the model-core boundary before the registry migration."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from contextlib import ExitStack, redirect_stdout
from queue import Queue
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

from dynamix import candidate_grid, constants, darts_core, dynamix_core, pce_narx
from dynamix.entrypoints import run_cli
from dynamix.progress import ProgressEvent, decode_progress, format_progress


VARIANTS = ("GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT")
MODELS = ("DynaMix", "PCE", *VARIANTS)
SERIES = tuple(f"TS_{number}" for number in range(1, 8))


class ForecastDispatchCharacterization(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.calls = []
        self.history = pd.DataFrame(
            {name: [number, float("nan"), number + 2] for number, name in enumerate(SERIES, 1)},
            index=pd.Index([100, 103, 105], name="event_id"),
        )
        self.future = pd.Index([107, 111, 115, 117, 121], name="event_id")
        for module, attribute, replacement in (
            (dynamix_core, "run_dynamix_forecast", self._dynamix),
            (pce_narx, "predict_pce_narx", self._pce),
            (darts_core, "run_darts_forecast", self._darts),
            (candidate_grid, "MODEL_NAMES", list(MODELS)),
            (candidate_grid, "TS_LIST", list(SERIES)),
            (run_cli, "ACTIVE_MODELS", MODELS),
            (run_cli, "_set_runtime_window", lambda _: None),
            (run_cli.DU, "load_lottery_data", lambda: (None, None, self.history)),
            (constants, "TS_COLUMNS", list(SERIES)),
            (constants, "DARTS_MODEL_TYPE", "TFT"),
            (constants, "DARTS_ENABLED", True),
            (constants, "PCE_ENABLED", True),
            (constants, "STATS_ENABLE_DYNAMIX", True),
            (constants, "STATS_ENABLE_DARTS", True),
            (constants, "STATS_ENABLE_PCE", True),
            (constants, "EXPORT_ENABLED", False),
        ):
            stack.enter_context(patch.object(module, attribute, replacement))

    def _record(self, model, frame, target, horizon, callback=None):
        self.calls.append((model, tuple(frame.columns), target, horizon, tuple(frame.index), bool(callback)))
        self.assertTrue(frame.iloc[-2 if len(frame) == 3 else 0].isna().all())

    def _dynamix(self, ts_df, target_col, forecast_horizon, progress_callback=None):
        self._record("DynaMix", ts_df, target_col, forecast_horizon, progress_callback)
        if progress_callback:
            progress_callback(2, forecast_horizon)
        values = {name: (-4.25 if name == "TS_1" else 10 + SERIES.index(name)) for name in ts_df}
        return {
            "forecast_df": pd.DataFrame(values, index=self.future[:forecast_horizon]),
            "html_path": "synthetic.html",
            "csv_path": "synthetic.csv",
        }

    def _pce(self, data, target_col, forecast_horizon, progress_callback=None):
        self._record("PCE", data, target_col, forecast_horizon, progress_callback)
        if progress_callback:
            progress_callback(3, forecast_horizon)
        return pd.DataFrame({"PCE_Pred": 88.75}, index=self.future[:forecast_horizon])

    def _darts(self, ts_df, target_col, forecast_horizon, model_type):
        self._record(model_type, ts_df, target_col, forecast_horizon)
        if model_type == "TCN":
            raise RuntimeError("synthetic TCN failure")
        if model_type == "LSTM":
            return None
        if model_type == "NBEATS":
            return {"forecast_df": pd.DataFrame()}
        value = float("nan") if model_type == "GRU" else 6.25
        return {"forecast_df": pd.DataFrame({target_col: value}, index=self.future[:forecast_horizon])}

    def _cli(self, *args):
        output = io.StringIO()
        with patch.object(sys, "argv", ["dynamix-cli", *args]), redirect_stdout(output):
            self.assertIsNone(run_cli.main())
        return output.getvalue()

    @staticmethod
    def _table_rows(output):
        return [
            [cell.strip() for cell in line.strip("|").split("|")]
            for line in output.splitlines() if line.startswith("|")
        ]

    def test_grid_collection_order_raw_values_errors_and_emitted_rows(self):
        with patch.object(candidate_grid, "_is_event_mode", return_value=True):
            forecasts, errors = candidate_grid.collect_model_forecasts_for_step(self.history, None)
            rows = candidate_grid.build_candidate_grid_rows(
                run_id="characterization", export_mode="incremental", model_forecasts=forecasts,
                true_row=self.history.iloc[0], dataset_index=106, step_num=6,
                step_date=pd.Timestamp("2026-03-06"), effective_window=3,
            )
        self.assertEqual(self.calls, [
            (model, (ts,), ts, 1, (100, 103, 105), False) for ts in SERIES for model in MODELS
        ])
        self.assertEqual(list(forecasts), list(MODELS))
        self.assertEqual(forecasts["DynaMix"]["TS_1"], -4.25)
        self.assertEqual(forecasts["PCE"]["TS_7"], 88.75)
        self.assertEqual(tuple(model for model, values in forecasts.items() if values),
                         ("DynaMix", "PCE", "Transformer", "TFT"))
        self.assertEqual([(error["ts"], error["model"]) for error in errors],
                         [(ts, model) for ts in SERIES for model in ("Darts:TCN", "GRU")])
        self.assertTrue(all(error["history_len"] == 3 for error in errors))
        self.assertEqual([error.get("kind") for error in errors], [None, "non_finite_prediction"] * len(SERIES))
        self.assertEqual([(row["ts"], row["model"], row["rounding_id"]) for row in rows], [
            (ts, model, rounding) for ts in SERIES for model in ("DynaMix", "PCE", "Transformer", "TFT")
            for rounding in range(1, 8)
        ])
        self.assertEqual((rows[0]["pred"], rows[0]["rounded"], rows[0]["index_mode"]), (-4.25, -4, "event"))
        self.assertEqual((rows[0]["run_id"], rows[0]["step_date"], rows[0]["window_rounds"]),
                         ("characterization", "2026-03-06T00:00:00", 3))

    def test_grid_respects_each_family_enable_flag(self):
        for flag, disabled in (
            ("STATS_ENABLE_DYNAMIX", ("DynaMix",)),
            ("STATS_ENABLE_PCE", ("PCE",)),
            ("PCE_ENABLED", ("PCE",)),
            ("STATS_ENABLE_DARTS", VARIANTS),
            ("DARTS_ENABLED", VARIANTS),
        ):
            with self.subTest(flag=flag), patch.object(constants, flag, False):
                self.calls.clear()
                forecasts, errors = candidate_grid.collect_model_forecasts_for_step(self.history, None)
                self.assertEqual([call[0] for call in self.calls], [
                    model for _ in SERIES for model in MODELS if model not in disabled
                ])
                for model in disabled:
                    self.assertEqual(forecasts[model], {})
                    self.assertFalse(any(error["model"].removeprefix("Darts:") == model for error in errors))

    def test_single_cli_preserves_calendar_labels_and_partial_failures(self):
        self.future = pd.date_range("2026-03-06", periods=5, freq="7D")
        with (
            patch.object(run_cli, "_is_event_mode", return_value=False),
            self.assertLogs(run_cli.log, level="ERROR") as messages,
        ):
            output = self._cli("--target", "TS_1", "--horizon", "5", "--window", "2")
        self.assertEqual(messages.output, ["ERROR:CLI:Darts-TCN failed: synthetic TCN failure"])
        self.assertEqual(self.calls, [
            (model, ("TS_1",), "TS_1", 5, (103, 105), False) for model in MODELS
        ])
        table = self._table_rows(output)
        self.assertEqual(table[0], ["Model", "Date", "TS_1"])
        self.assertEqual(table[2:], [
            ["DynaMix", "06/03/2026", "1"], ["PCE", "06/03/2026", "50"],
            ["GRU", "06/03/2026", "N/A"], ["LSTM", "N/A", "N/A"], ["TCN", "N/A", "N/A"],
            ["NBEATS", "N/A", "N/A"], ["Transformer", "06/03/2026", "6"], ["TFT", "06/03/2026", "6"],
        ])

    def test_single_cli_reports_each_core_error_and_respects_its_own_flags(self):
        with (
            patch.object(constants, "DARTS_ENABLED", False),
            patch.object(constants, "PCE_ENABLED", False),
            patch.object(dynamix_core, "run_dynamix_forecast", side_effect=ValueError("synthetic DynaMix")),
            patch.object(pce_narx, "predict_pce_narx", side_effect=ValueError("synthetic PCE")),
            self.assertLogs(run_cli.log, level="ERROR") as messages,
        ):
            output = self._cli("--target", "TS_1", "--horizon", "5")
        self.assertEqual(messages.output, [
            "ERROR:CLI:DynaMix failed: synthetic DynaMix",
            "ERROR:CLI:PCE-NARX failed: synthetic PCE",
        ])
        self.assertEqual(self.calls, [])
        self.assertEqual(self._table_rows(output)[2:], [
            ["DynaMix", "N/A", "N/A"], ["PCE", "N/A", "N/A"],
            ["Darts (All)", "Skipped", "Module Missing/Disabled"],
        ])

    def test_batch_cli_labels_come_from_first_available_position(self):
        def result(target, offset):
            number = SERIES.index(target)
            if number == 0:
                return None
            return pd.DataFrame(
                {target: [6.25]}, index=pd.Index([offset + number], name="event_id")
            )

        def pce(data, target_col, forecast_horizon):
            forecast = result(target_col, 200)
            return None if forecast is None else forecast.rename(columns={target_col: "PCE_Pred"})

        def darts(ts_df, target_col, forecast_horizon, model_type):
            return {"forecast_df": result(target_col, 300 + 10 * VARIANTS.index(model_type))}

        with (
            patch.object(run_cli, "_is_event_mode", return_value=True),
            patch.object(pce_narx, "predict_pce_narx", side_effect=pce),
            patch.object(darts_core, "run_darts_forecast", side_effect=darts),
        ):
            rows = self._table_rows(self._cli("--horizon", "5", "--no-window"))[2:]
        self.assertEqual(rows[1], ["PCE", "EventID=201", "N/A", *(["6"] * 6)])
        self.assertEqual(rows[2:], [
            [model, f"EventID={301 + 10 * index}", "N/A", *(["6"] * 6)]
            for index, model in enumerate(VARIANTS)
        ])

    def test_batch_cli_calls_dynamix_once_and_displays_all_seven_columns(self):
        with patch.object(run_cli, "_is_event_mode", return_value=True):
            output = self._cli("--horizon", "5", "--no-window")
        self.assertEqual(self.calls, [
            ("DynaMix", SERIES, "TS_1", 5, (100, 103, 105), False),
            *((model, (ts,), ts, 5, (100, 103, 105), False) for model in MODELS[1:] for ts in SERIES),
        ])
        table = self._table_rows(output)
        self.assertEqual(table[0], ["Model", "Event/Step", *SERIES])
        self.assertEqual([row[0] for row in table[2:]], list(MODELS))
        self.assertEqual(table[2], ["DynaMix", "EventID=107", "1", "11", "12", "13", "14", "12", "12"])
        self.assertEqual(table[6], ["TCN", *(["N/A"] * 8)])

    def test_list_models_does_not_load_or_forecast(self):
        self.assertEqual(
            self._cli("--list-models"),
            "DynaMix, PCE, GRU, LSTM, TCN, NBEATS, Transformer, TFT, "
            "naive-last, naive-freq, analytic-mode, analytic-mean\n",
        )
        self.assertEqual(self.calls, [])

    def test_worker_progress_labels_artifacts_results_and_finish_are_queued(self):
        try:
            from dynamix.entrypoints import gui
        except ModuleNotFoundError as error:
            if error.name not in {"tkinter", "_tkinter"}:
                raise
            self.skipTest("Tk is unavailable in this interpreter")
        class ObservedQueue(Queue):
            def __init__(self):
                super().__init__()
                self.sent = []

            def put(self, item, *args, **kwargs):
                self.sent.append(item)
                super().put(item, *args, **kwargs)

        app = SimpleNamespace(
            ts_df=self.history, gui_queue=ObservedQueue(), _forecast_running=True,
            progress_var=Mock(), status_var=Mock(), root=Mock(), run_btn=Mock(),
            _log_to_gui=Mock(), _set_status=Mock(),
        )
        app._process_gui_queue = lambda: gui.DynaMixLotteryApp._process_gui_queue(app)
        with patch.object(gui, "_is_event_mode", return_value=True):
            args = {
                "target_series": "TS_1", "fh": 5, "use_dynamix": True, "use_pce": True,
                "use_darts": True, "training_window_enabled": True, "effective_training_window": 2,
            }
            thread = Thread(target=gui.DynaMixLotteryApp._run_forecast_worker, args=(app, args), daemon=True)
            thread.start()
            thread.join(timeout=10)
            self.assertFalse(thread.is_alive())
        self.assertEqual(self.calls, [
            (model, SERIES, "TS_1", 5, (103, 105), callback)
            for model, callback in (("DynaMix", True), ("PCE", True), ("TFT", False))
        ])
        events = app.gui_queue.sent
        self.assertEqual([
            (label, decode_progress(line), index, count)
            for kind, label, line, index, count in (event for event in events if event[0] == "progress_record")
        ], [
            ("DynaMix", ProgressEvent("tk-forecast", 2, 5), 1, 3),
            ("PCE-NARX", ProgressEvent("tk-forecast", 3, 5), 2, 3),
            ("TFT", ProgressEvent("tk-forecast", 0, 5), 3, 3),
            ("TFT", ProgressEvent("tk-forecast", 5, 5), 3, 3),
        ])
        self.assertEqual([event[1] for event in events if event[0] == "status"], [
            "Running DynaMix forecast (1/3)...", "Running PCE-NARX forecast (2/3)...",
            "Running Darts-TFT forecast (3/3)...",
        ])
        self.assertIn(("log", "DynaMix outputs saved:\n  HTML: synthetic.html\n  CSV : synthetic.csv\n"), events)
        self.assertEqual(events[-2][0], "mdtable")
        self.assertIn("Forecast step/id (t+1): EventID=107", events[-2][1])
        self.assertEqual([row[0] for row in self._table_rows(events[-2][1])[2:]], ["DynaMix", "PCE", "TFT"])
        self.assertEqual(events[-1], ("finished",))
        self.assertFalse(app._forecast_running)

        app.progress_var.set.assert_not_called()
        with redirect_stdout(io.StringIO()):
            app._process_gui_queue()
        self.assertEqual([call.args[0] for call in app.status_var.set.call_args_list], [
            "DynaMix progress: 2/5 (model 1/3)", "PCE-NARX progress: 3/5 (model 2/3)",
            "TFT progress: 0/5 (model 3/3)", "TFT progress: 5/5 (model 3/3)",
        ])
        self.assertEqual(app.progress_var.set.call_count, 5)
        for call, expected in zip(app.progress_var.set.call_args_list, (40/3, 160/3, 200/3, 100, 100)):
            self.assertAlmostEqual(call.args[0], expected)
        self.assertTrue(app.gui_queue.empty())
        app._set_status.assert_called_with("Forecast(s) completed.")

        legacy = ("progress_model", "TFT", 0, 0, 3, 3)
        self.assertEqual(gui._encode_forecast_event(legacy), legacy)
        self.assertEqual(gui._forecast_progress_display(legacy), (0.0, "TFT progress: 0/0 (model 3/3)"))
        self.assertEqual(gui._encode_forecast_event(("log", "a message")), ("log", "a message"))
        self.assertIsNone(gui._forecast_progress_display(("progress_record", "TFT", "@progress {", 3, 3)))
        foreign_record = ("progress_record", "TFT", format_progress("stat", 5, 5), 3, 3)
        self.assertIsNone(gui._forecast_progress_display(foreign_record))
        overrun = ("progress_model", "TFT", 7, 5, 3, 3)
        self.assertEqual(gui._encode_forecast_event(overrun), overrun)
        self.assertEqual(gui._forecast_progress_display(overrun), (100.0, "TFT progress: 7/5 (model 3/3)"))


class FreshProcessDispatchCharacterization(unittest.TestCase):
    def run_forecast_process(self, program, *args, **config):
        checkout = Path(__file__).resolve().parents[2]
        source = checkout / "src"
        env = {
            **os.environ,
            "DYNAMIX_MODELS": "legacy",
            "DYNAMIX_ANALYTIC_SUMMARY": "mode",
            "DYNAMIX_NAIVE_SEED": "42",
            **config,
            "PYTHONPATH": os.pathsep.join(map(str, (source, checkout))),
            "DYNAMIX_TEST_SOURCE": str(source),
        }
        verify_checkout = '''
import os
from pathlib import Path
expected_source = Path(os.environ["DYNAMIX_TEST_SOURCE"]).resolve() / "dynamix"
assert Path(candidate_grid.__file__).resolve() == expected_source / "candidate_grid.py"
assert Path(run_cli.__file__).resolve() == expected_source / "entrypoints" / "run_cli.py"
'''
        result = subprocess.run(
            [sys.executable, "-c", program + "\n" + verify_checkout, *args], env=env, cwd=checkout,
            capture_output=True, text=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout, result.stderr

    def test_selection_order_in_fresh_processes(self):
        program = '''
import json
import sys
from types import ModuleType
for module in ("dynamix_core", "pce_narx", "darts_core"):
    name = f"dynamix.{module}"
    sys.modules[name] = ModuleType(name)
from dynamix import candidate_grid
from dynamix.entrypoints import run_cli
from dynamix.naive_core import naive_seed
print(json.dumps([candidate_grid.MODEL_NAMES, run_cli.ACTIVE_MODELS, naive_seed()]))
'''
        naive = ("naive-last", "naive-freq")
        for mode, expected in {
            "legacy": MODELS, "mixed": MODELS + naive, "naive": naive,
            "naive-last": naive[:1], "naive-freq": naive[1:], "analytic": ("analytic-mean",),
            "naive-analytic": (*naive, "analytic-mean"),
            "mixed-analytic": (*MODELS, *naive, "analytic-mean"),
        }.items():
            with self.subTest(mode=mode):
                output, _ = self.run_forecast_process(
                    program, DYNAMIX_MODELS=mode, DYNAMIX_ANALYTIC_SUMMARY="mean", DYNAMIX_NAIVE_SEED="719",
                )
                self.assertEqual(json.loads(output), [list(expected), list(expected), 719])

    def test_missing_darts_wrapper_and_backend_have_distinct_cli_outcomes(self):
        program = '''
import importlib.abc
import sys
import pandas as pd

class BlockImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"torch", "chaospy", "darts"} or fullname == sys.argv[1]:
            raise ModuleNotFoundError(f"fixture blocked {fullname}", name=fullname)

sys.meta_path.insert(0, BlockImports())
from dynamix import candidate_grid
from dynamix.entrypoints import run_cli
from dynamix import constants
constants.EXPORT_ENABLED = False
constants.INDEX_MODE = "event"
frame = pd.DataFrame({"TS_1": [2, 4]}, index=pd.Index([100, 103], name="event_id"))
run_cli.DU.load_lottery_data = lambda: (None, None, frame)
sys.argv = ["dynamix-cli", "--target", "TS_1", "--horizon", "5", "--no-window"]
run_cli.main()
'''
        wrapper_output, wrapper_stderr = self.run_forecast_process(program, "dynamix.darts_core")
        backend_output, backend_stderr = self.run_forecast_process(program, "darts")
        wrapper_rows = ForecastDispatchCharacterization._table_rows(wrapper_output)[2:]
        backend_rows = ForecastDispatchCharacterization._table_rows(backend_output)[2:]
        self.assertEqual(wrapper_rows[-1], ["Darts (All)", "Skipped", "Module Missing/Disabled"])
        self.assertEqual(backend_rows[-6:], [[variant, "N/A", "N/A"] for variant in VARIANTS])
        self.assertEqual(wrapper_stderr.count("Darts models disabled:"), 1)
        self.assertEqual(backend_stderr.count("Darts is not available. Import error:"), 6)
        for stderr in (wrapper_stderr, backend_stderr):
            self.assertEqual(stderr.count("PyTorch is not installed. DynaMix forecasting is disabled."), 1)
            self.assertEqual(stderr.count("Optional dependency 'chaospy' is not installed."), 1)
