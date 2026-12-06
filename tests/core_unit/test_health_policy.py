import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dynamix import health, health_probe
from dynamix.entrypoints import health as cli


class HealthPolicyTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.draws = self.root / "draws.csv"
        self.header = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
        self.row = "01/01/2026,1,2,3,4,5,1,2\n"
        self.draws.write_text(self.header + self.row * 200, encoding="utf-8")
        self.enterContext(patch.dict(os.environ, {
            "DYNAMIX_DATA_FILE": str(self.draws), "DYNAMIX_OUTPUT_DIR": str(self.root / "output"),
        }))
        self.missing = set()
        self.enterContext(patch.object(health, "_dependency", side_effect=self.dependency))
        self.enterContext(patch.object(health, "_has_upstream_source", return_value=True))
        self.enterContext(patch.object(health.metadata, "version", return_value="1.0"))

    def dependency(self, name):
        return {"status": "missing" if name in self.missing else "installed"}

    def invoke(self, *args):
        stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with contextlib.redirect_stdout(stream):
            code = cli.main(["--json", *args])
        report = json.loads(stream.buffer.getvalue())
        return report["status"], report["forecast_capability"], code

    def test_shallow_healthy_and_partial_dependencies(self):
        self.assertEqual(self.invoke(), ("healthy", "unverified", 0))
        self.missing.add("chaospy")
        self.assertEqual(self.invoke(), ("degraded", "unverified", 0))

    def test_cp314_missing_family_suggests_checking_wheels(self):
        self.missing.add("chaospy")
        with patch.object(health.sys, "version_info", (3, 14, 0)):
            entry = health._family("PCE", {name: self.dependency(name) for name in health.FAMILIES["PCE"]})
        self.assertEqual(entry["status"], "missing")
        self.assertIn("check cp314 wheel availability", entry["next_step"])
        self.assertNotIn("compiler missing", entry["reason"])

    def test_absent_models_are_degraded_in_both_modes(self):
        self.missing.update(("torch", "chaospy"))
        with patch.object(health_probe, "_invoke", side_effect=AssertionError("unexpected worker")):
            self.assertEqual(self.invoke(), ("degraded", "unavailable", 0))
            self.assertEqual(self.invoke("--deep"), ("degraded", "unavailable", 0))

    def test_installed_but_no_finite_forecasts_is_degraded(self):
        outcomes = {family: {"status": "failed", "models": {name: {"status": "failed"} for name in names}}
                    for family, names in health_probe.MODELS.items()}
        with patch.object(health_probe, "probe_runtime", return_value=outcomes):
            self.assertEqual(self.invoke("--deep"), ("degraded", "unavailable", 0))
            outcomes["PCE"] = {"status": "available", "models": {"PCE": {"status": "available"}}}
            self.assertEqual(self.invoke("--deep"), ("degraded", "available", 0))

    def test_invalid_missing_and_short_input_are_fatal_even_without_models(self):
        self.missing.update(("torch", "chaospy"))
        self.draws.write_text(self.header + self.row.replace(",5,1,2", ",5,1,99987") * 200, encoding="utf-8")
        self.assertEqual(self.invoke(), ("fatal", "unavailable", 2))
        self.draws.write_text(self.header + self.row, encoding="utf-8")
        self.assertEqual(self.invoke(), ("fatal", "unavailable", 2))
        self.draws.unlink()
        self.assertEqual(self.invoke(), ("fatal", "unavailable", 2))

    def test_core_or_output_failure_is_fatal(self):
        self.missing.add("scipy")
        self.assertEqual(self.invoke(), ("fatal", "unavailable", 2))
        self.missing.clear()
        with patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.draws / "output")}):
            self.assertEqual(self.invoke(), ("fatal", "unavailable", 2))
