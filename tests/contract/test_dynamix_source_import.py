"""The external forecaster can share our namespace without shadowing it."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TestDynaMixSourceImport(unittest.TestCase):
    def test_local_upstream_source_uses_package_namespace(self) -> None:
        repo_root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temporary:
            upstream = Path(temporary)
            package = upstream / "src" / "dynamix"
            model = package / "model"
            utilities = package / "utilities"
            model.mkdir(parents=True)
            utilities.mkdir()
            (model / "__init__.py").write_text("", encoding="utf-8")
            (utilities / "__init__.py").write_text("", encoding="utf-8")
            (model / "forecaster.py").write_text(
                "class DynaMixForecaster: pass\n", encoding="utf-8"
            )
            (utilities / "utilities.py").write_text(
                "from ..model.forecaster import DynaMixForecaster\n"
                "def load_hf_model(model_name): return DynaMixForecaster()\n",
                encoding="utf-8",
            )

            script = (
                "import sys\n"
                "from pathlib import Path\n"
                "from unittest.mock import patch\n"
                "from dynamix import dynamix_core as core\n"
                "before = list(sys.path)\n"
                "with patch.object(core, '_resolve_dynamix_repo_dir', return_value=Path(sys.argv[1])):\n"
                "    core._import_dynamix()\n"
                "assert core._DYNAMIX_AVAILABLE\n"
                "assert core._DYNAMIX_ForecasterClass.__name__ == 'DynaMixForecaster'\n"
                "assert core._DYNAMIX_load_hf_model('test').__class__ is core._DYNAMIX_ForecasterClass\n"
                "assert sys.path == before\n"
            )
            env = os.environ.copy()
            env["PYTHONPATH"] = os.pathsep.join(
                [str(repo_root / "src"), str(repo_root)]
            )
            completed = subprocess.run(
                [sys.executable, "-c", script, str(upstream)],
                cwd=temporary,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
