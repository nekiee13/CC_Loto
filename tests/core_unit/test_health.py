"""Health collection on synthetic data and controlled installations."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dynamix import health


HEADER = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
ROW = "01/01/2026,1,2,3,4,5,1,2\n"


class HealthReportTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / "draws.csv"
        self.data.write_text(HEADER + ROW * 200, encoding="utf-8")
        self.output = self.root / "nested" / "output"
        self.enterContext(patch.dict(os.environ, {
            "DYNAMIX_DATA_FILE": str(self.data), "DYNAMIX_OUTPUT_DIR": str(self.output),
            "DYNAMIX_MODEL_CACHE_DIR": str(self.root / "cache"),
        }))

    def collect(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            report = health.build_health_report()
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        return report

    def test_installed_dependencies_and_valid_draws(self):
        before = self.data.read_bytes()
        with patch.object(health, "_dependency", return_value={"status": "installed", "version": "1"}), \
                patch.object(health, "_has_upstream_source", return_value=True):
            report = self.collect()
        self.assertEqual(report["data"], {"status": "valid", "domain_valid": True, "present": True,
                                         "shape": [200, 8]})
        self.assertEqual(report["device"]["status"], "unverified")
        self.assertTrue(all(entry["status"] == "installed" for entry in report["optional"].values()))
        self.assertEqual(report["output"], {"status": "writable", "creatable": True})
        self.assertEqual(self.data.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.data])

    def test_optionals_missing_and_no_source(self):
        def dependency(name):
            return {"status": "installed" if name in health.CORE else "missing"}

        with patch.object(health, "_dependency", side_effect=dependency), \
                patch.object(health, "_has_upstream_source", return_value=False):
            report = self.collect()
        self.assertEqual(report["optional"]["DynaMix"]["dependencies"]["upstream_source"]["status"], "missing")
        for entry in report["optional"].values():
            self.assertEqual(entry["status"], "missing")
            self.assertEqual(len(entry["next_step"].splitlines()), 1)

    def test_configured_missing_file_does_not_fall_back(self):
        with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(self.root / "gone.csv")}):
            self.assertEqual(self.collect()["data"]["status"], "missing")

    def test_domain_and_parse_failures_do_not_leak_input(self):
        for csv in (
            HEADER + ROW.replace("01/01/2026", "secret-invalid-date"),
            HEADER.replace("TS_7", "secret-invalid-header") + ROW,
            HEADER + ROW.replace(",5,1,2", ",5,1,999987"),
            HEADER + ROW.replace(",5,1,2", ",5,1,3.45678"),
            HEADER + ROW.replace(",5,1,2", ",5,1,nan"),
            HEADER + '01/01/2026,"secret-unterminated',
        ):
            with self.subTest(csv=csv):
                self.data.write_text(csv, encoding="utf-8")
                report = self.collect()
                self.assertEqual(report["data"]["status"], "invalid")
                for private in ("secret-", "999987", "3.45678"):
                    self.assertNotIn(private, json.dumps(report))

    def test_valid_but_short_history_is_identified(self):
        self.data.write_text(HEADER + ROW, encoding="utf-8")
        data = self.collect()["data"]
        self.assertEqual(data["status"], "insufficient_history")
        self.assertTrue(data["domain_valid"])

    def test_existing_output_and_file_as_ancestor(self):
        self.output.mkdir(parents=True)
        sentinel = self.output / "keep"
        sentinel.touch()
        self.assertEqual(self.collect()["output"], {"status": "writable", "creatable": False})
        self.assertEqual(list(self.output.iterdir()), [sentinel])
        with patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(sentinel / "output")}):
            self.assertEqual(self.collect()["output"]["status"], "unwritable")

    def test_shallow_imports_in_fresh_process(self):
        source = Path(__file__).resolve().parents[2] / "src"
        script = """
import json, sys
from pathlib import Path
source = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(source))
from dynamix import constants, health
for module in (health, constants):
    assert Path(module.__file__).resolve().is_relative_to(source), module.__file__
r = health.build_health_report()
for name in ('torch', 'darts', 'chaospy', 'pulp', 'streamlit', 'dynamix.device',
             'dynamix.dynamix_core', 'dynamix.pce_narx', 'dynamix.darts_core'):
    assert name not in sys.modules, name
print(json.dumps(r))
"""
        child = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(source)], capture_output=True, text=True,
                               cwd=self.root, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stderr, "")
        self.assertEqual(json.loads(child.stdout)["data"]["status"], "valid")
        self.assertEqual(list(self.root.iterdir()), [self.data])

    def test_no_site_packages_still_returns_structured_diagnostics(self):
        source = Path(__file__).resolve().parents[2] / "src"
        script = """
import json, sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from dynamix import constants, health
for module in (health, constants):
    assert Path(module.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()), module.__file__
print(json.dumps(health.build_health_report()))
"""
        child = subprocess.run([sys.executable, "-I", "-S", "-c", script, source],
                               capture_output=True, text=True, cwd=self.root, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        report = json.loads(child.stdout)
        self.assertEqual(report["core"]["numpy"]["status"], "missing")
        self.assertEqual(report["data"]["status"], "unverified")
        self.assertEqual(report["optional"]["Streamlit"]["status"], "missing")
