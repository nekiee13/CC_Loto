import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dynamix.demo import generate


class CoverageProvenance(unittest.TestCase):
    def test_worker_failure_is_recorded_in_incremental_and_rebuilt_exports(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        checkout = Path(__file__).resolve().parents[2]
        source = root / "synthetic-worker-failure.csv"
        generate(source, 202, 196)
        lines = source.read_bytes().splitlines(keepends=True)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                   DYNAMIX_MODELS="naive", DYNAMIX_DATA_FILE=str(source),
                   DYNAMIX_MODEL_CACHE_DIR=str(root / "Cache"), DYNAMIX_OUTPUT_DIR=str(root / "Output"))
        script = """
from unittest.mock import patch
from dynamix import stat
def collect(history_df, **kwargs):
    forecasts = {model: {} for model in stat.MODEL_NAMES}
    forecasts[stat.MODEL_NAMES[0]] = history_df.iloc[-1].to_dict()
    return forecasts, [
        {"model": "Darts:GRU", "ts": "TS_1", "error": "synthetic worker failure"}]
with (patch.object(stat, "MODEL_NAMES", [*stat.MODEL_NAMES, "GRU"]),
      patch.object(stat, "collect_model_forecasts_for_step", side_effect=collect)):
    stat.main()
"""
        exports = root / "Output/Reports/Exports/StatGrid"
        seen = set()
        for count, options in [(200, []), (202, ["--resume", "latest", "--statgrid-export", "full"])]:
            source.write_bytes(b"".join(lines[:count + 1]))
            child = subprocess.run([sys.executable, "-c", script, "--warmup", "198", "--workers", "1",
                                    *options], cwd=root, env=env, capture_output=True, timeout=90)
            self.assertEqual(child.returncode, 0, child.stderr[-3000:])
            plan_path, = set(exports.glob("*/coverage.json")) - seen
            seen.add(plan_path)
            self.assertEqual(json.loads(plan_path.read_bytes())["failures"],
                             [[event, "GRU", "TS_1"] for event in range(198, count)])

    def test_installed_resume_full_export_and_optimizer_children(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        checkout = Path(__file__).resolve().parents[2]
        source = root / "synthetic-coverage.csv"
        fixture = root / "synthetic-original.csv"
        generate(fixture, 212, 196)
        lines = fixture.read_bytes().splitlines(keepends=True)
        output = root / "Output"
        exports = output / "Reports/Exports/StatGrid"
        optimization = output / "Reports/Optimization"
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                   DYNAMIX_MODELS="naive", DYNAMIX_DATA_FILE=str(source),
                   DYNAMIX_MODEL_CACHE_DIR=str(root / "Cache"), DYNAMIX_OUTPUT_DIR=str(output))

        def run(module, *args):
            child = subprocess.run([sys.executable, "-m", module, *args], cwd=root, env=env,
                                   capture_output=True, timeout=120, text=True, errors="replace")
            self.assertEqual(child.returncode, 0, (child.stdout + child.stderr)[-4000:])
            return child.stdout + child.stderr

        def stat(*options):
            before = set(exports.iterdir()) if exports.exists() else set()
            log = run("dynamix.stat", "--warmup", "198", "--workers", "1", *options)
            directory, = set(exports.iterdir()) - before
            return directory, log

        source.write_bytes(b"".join(lines[:201]))
        initial, _ = stat()
        original = json.loads((initial / "coverage.json").read_bytes())
        self.assertEqual(original["input_csv_sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(original["events"], [198, 199])
        source.write_bytes(b"".join(lines[:205]))
        appended, _ = stat("--resume", "latest")
        extra = json.loads((appended / "coverage.json").read_bytes())
        self.assertEqual(extra["events"], list(range(200, 204)))
        self.assertEqual([s["relationship"] for s in extra["training_segments"]], ["initial", "added draws"])
        # Replace an earlier observation, preserving the date and sorted numeric positions.
        lines[2] = lines[2].split(b",", 1)[0] + b"," + lines[3].split(b",", 1)[1]
        source.write_bytes(b"".join(lines[:209]))
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        full, log = stat("--resume", "latest", "--statgrid-export", "full", "--statgrid-dedupe")
        self.assertIn("Mixed draw data", log)
        plan = json.loads((full / "coverage.json").read_bytes())
        self.assertEqual(plan["events"], list(range(198, 208)))
        self.assertEqual(plan["input_csv_sha256"], digest)
        history = plan["training_segments"]
        self.assertEqual([(s["first_step"], s["last_step"]) for s in history],
                         [(198, 199), (200, 203), (204, 207)])
        self.assertEqual(history[-1]["relationship"], "changed history")
        source.write_bytes(b"".join(lines))
        def optimize(*args):
            run("dynamix.entrypoints.orchestrator", "--run-id", full.name, "--optimizer", "greedy",
                "--max-tickets", "1", "--baseline-seeds", "1", *args)
        optimize("--train-end-step", "6")
        ordinary = json.loads((optimization / "summary_current.json").read_bytes())
        self.assertEqual(ordinary["input_csv_sha256"], digest)
        self.assertEqual(ordinary["equity"]["events"], ordinary["slice"]["eval_steps_dataset_index"])
        self.assertEqual(ordinary["training_segments"], history)
        coverage = ordinary["backtest_coverage"]
        self.assertTrue(coverage["planned"])
        self.assertEqual(coverage["events"], plan["events"])
        self.assertTrue(all(c in "012" for row in coverage["codes"] for c in row))
        optimize("--train-end-step", "6", "--resume", "latest")
        resumed = json.loads((optimization / "summary_current.json").read_bytes())
        self.assertEqual(resumed["backtest_coverage"], coverage)
        self.assertEqual(resumed["scoreboard"], ordinary["scoreboard"])
        self.assertEqual(resumed["equity"], ordinary["equity"])

        optimize("--validation", "walk-forward", "--fold-train-size", "6", "--fold-eval-size", "4")
        fold, = (optimization / "WalkForward").rglob("summary_current.json")
        self.assertEqual(json.loads(fold.read_bytes())["input_csv_sha256"], digest)
        optimize("--train-end-step", "6", "--control", "permutation", "--control-replicates", "1",
                 "--control-seed", "196")
        shuffled, = (optimization / "Permutation").rglob("shuffle_1/summary_current.json")
        child = json.loads(shuffled.read_bytes())
        self.assertEqual(child["input_csv_sha256"], digest)
        self.assertIn("reassigned", child["coverage_unavailable"])
        self.assertNotIn("backtest_coverage", child)

        # Change only a gzip header's timestamp. The name and expanded rows stay identical.
        shard = next(full.glob("grid_part_*.csv.gz"))
        raw = bytearray(shard.read_bytes())
        raw[4] ^= 1
        shard.write_bytes(raw)
        optimize("--train-end-step", "6", "--resume", "latest")
        stale = json.loads((optimization / "summary_current.json").read_bytes())
        self.assertNotIn("backtest_coverage", stale)
        self.assertNotIn("equity", stale)
        self.assertIn("no matching full grid", stale["coverage_unavailable"])
        self.assertEqual(stale["scoreboard"], ordinary["scoreboard"])
        optimize("--train-end-step", "6")
        fallback = json.loads((optimization / "summary_current.json").read_bytes())
        self.assertNotIn("input_csv_sha256", fallback)
        self.assertFalse(fallback["backtest_coverage"]["planned"])
        self.assertEqual(fallback["scoreboard"], ordinary["scoreboard"])
        self.assertEqual(fallback["permutation_experiment_identity"], ordinary["permutation_experiment_identity"])
        (full / "coverage.json").unlink()
        optimize("--train-end-step", "6")
        absent = json.loads((optimization / "summary_current.json").read_bytes())
        self.assertEqual(absent["permutation_experiment_identity"], ordinary["permutation_experiment_identity"])
