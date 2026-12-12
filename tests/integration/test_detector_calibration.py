"""Default public-path calibration. History seed fixed before confirmation in the U14 matrix."""
import tempfile
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

from dynamix.detector_calibration import run_history


class DetectorCalibration(unittest.TestCase):
    def test_child_uses_running_source_copy(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        repo = Path(__file__).resolve().parents[2]
        for folder in ("src/dynamix", "opt"):
            shutil.copytree(repo / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        with (root / "src/dynamix/demo.py").open("w") as stream:
            stream.write("raise RuntimeError('source-copy generator reached')\n")
        # Import the experiment from the copy while the installed distribution points elsewhere.
        script = ("import sys; sys.path[:0] = sys.argv[1:3]; "
                  "from dynamix.detector_calibration import run_history; "
                  "run_history('experiment', 200, 14001, 1)")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (repo / "src", repo))))
        child = subprocess.run([sys.executable, "-c", script, str(root / "src"), str(root)],
                               cwd=root, env=env, capture_output=True, timeout=90)
        self.assertNotEqual(child.returncode, 0)
        self.assertIn("source-copy generator reached", (root / "experiment/generate.log").read_text())

    def test_planted_history(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        started = time.monotonic()
        result = run_history(root / "plant", 200, seed=14001, weight=10)
        row = result["greedy"]
        self.assertEqual(result["inclusions"], 200)
        self.assertEqual((row["verdict"], row["verdict_reason"]),
                         ("NO_EDGE", "Interval includes a nonpositive edge"),
                         f"Measured planted-fixture behavior changed: {row}")
        print(f"U14 planted public pipeline: {time.monotonic()-started:.3f}s; "
              f"completed economic miss ({row['verdict_reason']})", flush=True)

    def test_fair_history(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        started = time.monotonic()
        result = run_history(root / "fair", 200, seed=14001, weight=1)
        row = result["greedy"]
        self.assertFalse(result["detected"], f"Fair history claimed an economic edge: {row}")
        print(f"U14 fair public pipeline: {time.monotonic()-started:.3f}s; "
              f"{row['verdict']} ({row['verdict_reason']})", flush=True)
