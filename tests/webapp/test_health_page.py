import json
import os
from pathlib import Path
import shutil
import subprocess
import sysconfig
import tempfile
import unittest
from unittest.mock import patch

from dynamix import health


class HealthPageTest(unittest.TestCase):
    def setUp(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise

        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.draws = self.root / "synthetic.csv"
        self.draws.write_text(
            "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
            + "01/01/2026,1,2,3,4,5,1,2\n" * 200, encoding="utf-8"
        )
        self.enterContext(patch.dict(os.environ, {
            "DYNAMIX_DATA_FILE": str(self.draws),
            "DYNAMIX_OUTPUT_DIR": str(self.root / "output"),
            "DYNAMIX_MODEL_CACHE_DIR": str(self.root / "cache"),
        }))
        package = Path(__file__).resolve().parents[2] / "src/dynamix"
        self.assertEqual(Path(health.__file__).resolve(), package / "health.py")
        self.page = AppTest.from_file(str(package / "webapp/app.py"), default_timeout=60).run()
        self.assertFalse(self.page.exception)
        self.assertEqual(self.page.header[0].value, "Home")

    def render_health(self):
        from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage

        storage = MemoryMediaFileStorage("/mock/media")
        with (
            patch("streamlit.testing.v1.app_test.MemoryMediaFileStorage", return_value=storage),
            patch.object(health, "build_health_report", wraps=health.build_health_report) as collect,
            patch("dynamix.webapp.state.read_project_status",
                  side_effect=AssertionError("Health must use the shared health report")),
        ):
            self.page.sidebar.radio[0].set_value("Health").run()
            self.assertFalse(self.page.exception)
            self.assertEqual(self.page.header[0].value, "Health")
            collect.assert_called_once_with()
        badges = {metric.label: metric.value for metric in self.page.metric}
        url = self.page.get("download_button")[0].proto.url
        return badges, storage.get_file(url.rsplit("/", 1)[1]).content

    def test_badges_with_only_core_and_streamlit(self):
        discover = health._dependency

        def core_and_streamlit(name):
            if name in health.CORE or name == "streamlit":
                return discover(name)
            return {"status": "missing", "version": None}

        with patch.object(health, "_dependency", side_effect=core_and_streamlit):
            badges, payload = self.render_health()
        self.assertEqual(badges, {
            "Overall health": "degraded", "Forecast capability": "unavailable",
            "Draw data": "valid", "DynaMix": "missing", "PCE": "missing", "Darts": "missing",
            "GPU / CPU": "CPU (CUDA unavailable)", "MILP": "missing", "Output": "writable",
        })
        self.assertEqual(json.loads(payload)["optional"]["Streamlit"]["status"], "installed")

    def test_download_bytes_match_installed_cli_for_valid_and_missing_data(self):
        cli = shutil.which("dynamix-health", path=sysconfig.get_path("scripts"))
        if cli is None:
            self.skipTest("Install the package to exercise its generated health console script")
        # Record the two modules actually loaded by the generated console script.
        source = Path(__file__).resolve().parents[2] / "src"
        audit = self.root / "cli-audit"
        audit.mkdir()
        marker = self.root / "cli-source.json"
        (audit / "sitecustomize.py").write_text(
            "import atexit, json, os, sys\n"
            "from pathlib import Path\n"
            "def record():\n"
            "    names = ('dynamix.health', 'dynamix.entrypoints.health')\n"
            "    paths = [sys.modules[n].__file__ for n in names if n in sys.modules]\n"
            "    Path(os.environ['HEALTH_TEST_MARKER']).write_text(json.dumps(paths))\n"
            "atexit.register(record)\n", encoding="utf-8"
        )
        paths = [str(source), str(audit)]
        if os.environ.get("PYTHONPATH"):
            paths.append(os.environ["PYTHONPATH"])
        child_env = dict(os.environ, PYTHONPATH=os.pathsep.join(paths), HEALTH_TEST_MARKER=str(marker))
        for data_status, exit_code in (("valid", 0), ("missing", 2)):
            with self.subTest(data_status=data_status):
                if data_status == "missing":
                    self.draws.unlink()
                badges, payload = self.render_health()
                marker.unlink(missing_ok=True)
                result = subprocess.run([cli, "--json"], cwd=self.root, env=child_env,
                                        capture_output=True, timeout=30)
                self.assertEqual([Path(p).resolve() for p in json.loads(marker.read_text())],
                                 [source / "dynamix/health.py", source / "dynamix/entrypoints/health.py"])
                self.assertEqual(result.returncode, exit_code, result.stderr)
                self.assertEqual(result.stdout, payload)
                report = json.loads(payload)
                self.assertEqual(badges["Draw data"], data_status)
                self.assertEqual(badges["Overall health"], report["status"])
                self.assertEqual(badges["Forecast capability"], report["forecast_capability"])
                if exit_code:
                    self.assertEqual((badges["Overall health"], badges["Forecast capability"]),
                                     ("fatal", "unavailable"))
