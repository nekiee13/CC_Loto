import ctypes
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import pandas as pd

from dynamix import health_probe as probe


class ProbeContracts(unittest.TestCase):
    def setUp(self):
        self.data = pd.DataFrame({"TS_1": range(72)})

    def test_dispatch_all_eight_through_adapter_interfaces(self):
        from types import ModuleType
        from unittest.mock import Mock
        import dynamix
        from dynamix import constants

        modules = {}
        for name in ("darts_core", "dynamix_core", "pce_narx"):
            module = ModuleType("dynamix." + name)
            modules[module.__name__] = module
            self.enterContext(patch.object(dynamix, name, module, create=True))
        self.enterContext(patch.dict(sys.modules, modules))
        dm, pce, darts = dynamix.dynamix_core, dynamix.pce_narx, dynamix.darts_core
        dm.run_dynamix_forecast = Mock(return_value={"forecast_df": pd.DataFrame({"TS_1": [3.]})})
        pce.predict_pce_narx = Mock(return_value=pd.DataFrame({"PCE_Pred": [3.], "PCE_Lower": [2.],
                                                             "PCE_Upper": [4.]}))
        def darts_forecast(frame, target, horizon, model):
            return {"model_type": model, "forecast_df": pd.DataFrame(
                [[3.] + [pd.NA] * 6], columns=constants.TS_COLUMNS)}
        darts.run_darts_forecast = Mock(side_effect=darts_forecast)
        expected = ["DynaMix", "PCE", "GRU", "LSTM", "TCN", "NBEATS", "Transformer", "TFT"]
        tested = []
        for family, models in probe.MODELS.items():
            for model in models:
                with self.subTest(model=model):
                    self.assertEqual(probe._run_model(family, model, self.data), {"status": "available"})
                    tested.append(model)
        self.assertEqual(tested, expected)
        self.assertEqual([call.args[-1] for call in darts.run_darts_forecast.call_args_list], expected[2:])
        dm.run_dynamix_forecast.assert_called_once_with(self.data, "TS_1", 1)
        pce.predict_pce_narx.assert_called_once_with(self.data, "TS_1", 1)

    def test_adapter_error_payload_is_failed(self):
        from types import SimpleNamespace
        adapter = SimpleNamespace(run_darts_forecast=lambda *args: {"error": "broken neural import"})
        with patch("dynamix.darts_core", adapter, create=True):
            result = probe._run_model("Darts", "TCN", self.data)
        self.assertEqual(result["status"], "failed")
        self.assertIn("broken neural import", result["reason"])
        self.assertTrue(result["next_step"])

    def test_adapter_error_omits_local_paths(self):
        private_file = Path.home() / "cache" / "weights.bin"
        with patch.object(probe, "_forecast", side_effect=FileNotFoundError(str(private_file))):
            model = probe._run_model("DynaMix", "DynaMix", self.data)
        self.assertIn("FileNotFoundError", model["reason"])
        self.assertNotIn(str(Path.home()), model["reason"])

    def test_invalid_forecast_frames(self):
        for value in (None, pd.DataFrame({"TS_1": [float("inf")]}),
                      pd.DataFrame({"TS_1": [1., 2.]}), pd.DataFrame({"wrong": [1.]})):
            with self.subTest(frame=value), patch.object(probe, "_forecast", return_value=(value, ["TS_1"], "TS_1")):
                self.assertEqual(probe._run_model("DynaMix", "DynaMix", self.data)["status"], "failed")

    def test_missing_local_weights_reported_after_adapter_returns_none(self):
        class LocalEntryNotFoundError(Exception):
            pass

        def missing(*_args):
            try:
                raise LocalEntryNotFoundError()
            except LocalEntryNotFoundError:
                logging.getLogger("dynamix.dynamix_core").exception("Model configuration missing")
            return None, ["TS_1"], "TS_1"

        with patch.object(probe, "_forecast", side_effect=missing):
            result = probe._run_model("DynaMix", "DynaMix", self.data)
        self.assertEqual(result["status"], "missing")
        self.assertIn("cache", result["reason"])

    def test_cleanup_timeout_after_forecast_preserves_model_evidence(self):
        events = [{"started": "PCE"}, {"model": "PCE", "result": {"status": "available"}}]
        with patch.object(probe, "_invoke", return_value=(events, "Family timeout during cleanup.")):
            family = probe.probe_family("PCE")
        self.assertEqual(family["status"], "failed")
        self.assertEqual(family["models"]["PCE"]["status"], "available")
        self.assertIn("cleanup", family["reason"])

    def test_worker_uses_parents_checkout_ahead_of_conflicting_installation(self):
        source = Path(probe.__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            other = root / "dynamix"
            other.mkdir()
            (other / "__init__.py").touch()
            (other / "health_probe.py").write_text("raise RuntimeError('wrong checkout')")
            # The worker must also preserve unrelated entries of the inherited module path.
            (root / "torch.py").write_text("class cuda:\n    is_available = staticmethod(lambda: False)\n")
            script = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from dynamix import health_probe
assert Path(health_probe.__file__).resolve() == Path(sys.argv[1]) / 'dynamix/health_probe.py'
print(json.dumps(health_probe._invoke('device', 15)))
"""
            result = subprocess.run([sys.executable, "-I", "-c", script, str(source)],
                                    cwd=root, env=dict(os.environ, PYTHONPATH=str(root)),
                                    capture_output=True, check=True, timeout=25)
            events, error = json.loads(result.stdout)
            self.assertIsNone(error)
            self.assertEqual(events, [{"device": {"status": "verified", "device": "CPU"}}])

    def test_worker_with_wrong_or_absent_source_cannot_claim_success(self):
        success = {"model": "PCE", "result": {"status": "available"}}
        for events in ([{"source": "other/health_probe.py"}, success], [success]):
            with self.subTest(events=events):
                lines = "\n".join(map(json.dumps, events))
                script = f"import sys;from pathlib import Path;Path(sys.argv[1]).write_text({lines!r})"
                family = probe.probe_family("PCE", 5, command=[sys.executable, "-c", script])
                self.assertEqual(family["status"], "failed")
                model = family["models"]["PCE"]
                self.assertEqual(model["status"], "failed")
                self.assertIn("source", model["reason"])
                self.assertIn("installation", model["next_step"])
                self.assertNotIn("chaospy", model["next_step"])

    def test_nonfinite_pce_interval_is_failed(self):
        frame = pd.DataFrame({"PCE_Pred": [3.], "PCE_Lower": [2.], "PCE_Upper": [float("inf")]})
        with patch.object(probe, "_forecast", return_value=(frame, list(frame.columns), "PCE_Pred")):
            outcome = probe._run_model("PCE", "PCE", self.data)
        self.assertEqual(outcome["status"], "failed")
        self.assertIn("non-finite", outcome["reason"])

    def test_timeout_keeps_completed_results_and_reaps_worker(self):
        # A PID handle verifies termination even when a temporary file remains readable.
        with tempfile.TemporaryDirectory() as work:
            pid_path = Path(work) / "worker.pid"
            script = """
import json, os, subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
Path(sys.argv[1]).write_text(f"{os.getpid()} {child.pid}")
with Path(sys.argv[3]).open('w', encoding='utf-8') as stream:
    for event in [{'source': sys.argv[2]}, {'started': 'GRU'}, {'model':'GRU', 'result':{'status':'available'}}, {'started':'LSTM'}]:
        print(json.dumps(event), file=stream, flush=True)
time.sleep(60)
"""
            started = time.monotonic()
            source = str(Path(probe.__file__).resolve())
            outcome = probe.probe_family("Darts", 4, command=[sys.executable, "-c", script, str(pid_path), source])
            elapsed = time.monotonic() - started
            self.assertLess(elapsed, 4)
            self.assertEqual(outcome["status"], "failed")
            results = outcome["models"]
            self.assertEqual([r["status"] for r in results.values()],
                             ["available", "failed", "skipped", "skipped", "skipped", "skipped"])
            self.assertIn("timeout", results["LSTM"]["reason"])
            pids = [int(value) for value in pid_path.read_text().split()]
            self.assertEqual(len(pids), 2)
            for pid in pids:
                if os.name == "nt":
                    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel.OpenProcess.restype = ctypes.c_void_p
                    handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
                    if handle:
                        try:
                            self.assertEqual(kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0), 0)
                        finally:
                            kernel.CloseHandle(ctypes.c_void_p(handle))
                    else:
                        self.assertEqual(ctypes.get_last_error(), 87)  # no process with this PID
                else:
                    # An orphan can briefly be a zombie until the host's init reaps it.
                    # Its PID still exists, but it can no longer run or retain open files.
                    status = Path(f"/proc/{pid}/stat")
                    try:
                        os.kill(pid, 0)
                        self.assertEqual(status.read_text().rsplit(")", 1)[1].split()[0], "Z")
                    except (ProcessLookupError, FileNotFoundError):
                        pass
            succeeding = r"""
import json, sys
from pathlib import Path
events = [{"source": sys.argv[1]}, {"model": "PCE", "result": {"status": "available"}}]
Path(sys.argv[2]).write_text('\n'.join(map(json.dumps, events)))
"""
            following = probe.probe_family("PCE", 4, command=[sys.executable, "-c", succeeding, source])
            self.assertEqual(following["models"]["PCE"]["status"], "available")
