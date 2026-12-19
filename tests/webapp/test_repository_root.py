"""Protect the launch directory and the callers' separate resolution policies."""

from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from dynamix import data_utils, dynamix_core
from dynamix.webapp import runner


REPO_ROOT = Path(__file__).resolve().parents[2]


class TestRepositoryRoot(unittest.TestCase):
    def _mock_launchers(self):
        posix = self.enterContext(patch.object(runner.subprocess, "Popen"))
        windows = ModuleType("dynamix.webapp.windows_runner")
        windows.WindowsJobProcess = Mock()
        self.enterContext(patch.dict(sys.modules, {windows.__name__: windows}))
        return posix, windows.WindowsJobProcess

    def test_callers_resolve_the_repository_root(self):
        for module in (data_utils, dynamix_core, runner):
            with self.subTest(module=module.__name__):
                self.assertEqual(module._repo_root(), REPO_ROOT)

    def test_launch_passes_repository_root_as_default_cwd(self):
        posix, windows = self._mock_launchers()
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "job.log"
            with patch.object(runner, "os", SimpleNamespace(name="posix")):
                job = runner.start_job(["fixture"], log_path)
                try:
                    self.assertEqual(posix.call_count, 1)
                    self.assertEqual(posix.call_args.kwargs["cwd"], str(REPO_ROOT))
                finally:
                    job._logfile.close()
            with patch.object(runner, "os", SimpleNamespace(name="nt")):
                runner.start_job(["fixture"], log_path)
                self.assertEqual(windows.call_count, 1)
                self.assertEqual(windows.call_args.args[1], str(REPO_ROOT))

    def test_resolution_failure_falls_back_only_for_data_callers(self):
        posix, windows = self._mock_launchers()
        with tempfile.TemporaryDirectory() as temp:
            log_path = Path(temp) / "job.log"
            with patch.object(Path, "resolve", side_effect=OSError("cannot resolve repository")):
                for module in (data_utils, dynamix_core):
                    with self.subTest(module=module.__name__):
                        self.assertEqual(module._repo_root(), Path.cwd())
                for platform in ("posix", "nt"):
                    with self.subTest(platform=platform):
                        with patch.object(runner, "os", SimpleNamespace(name=platform)):
                            with self.assertRaisesRegex(OSError, "cannot resolve repository"):
                                job = runner.start_job(["fixture"], log_path)
                                if job._logfile is not None:
                                    job._logfile.close()
        posix.assert_not_called()
        windows.assert_not_called()
