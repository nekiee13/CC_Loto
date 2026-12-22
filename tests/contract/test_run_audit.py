import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dynamix.backtest import _observed_model_names
from dynamix.demo import generate
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards


class RunAuditContract(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="private-audit-sentinel-")))
        self.output = self.root / "Output"
        self.draws = self.root / "synthetic.csv"
        checkout = Path(__file__).resolve().parents[2]
        self.env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                        DYNAMIX_MODELS="naive-last", DYNAMIX_DATA_FILE=str(self.draws),
                        DYNAMIX_OUTPUT_DIR=str(self.output), DYNAMIX_MODEL_CACHE_DIR=str(self.root / "Cache"))

    def run_cli(self, module, *args, env=None):
        return subprocess.run([sys.executable, "-m", module, *args], cwd=self.root, env=env or self.env,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)

    def records(self):
        records = []
        for path in self.output.glob("Audits/*/audit.json"):
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("private-audit-sentinel", raw)
            self.assertNotIn("draw-value-sentinel", raw)
            records.append(json.loads(raw))
        return sorted(records, key=lambda record: record["started_utc"])

    def test_stat_success_and_resume_refusal(self):
        generate(self.draws, 200, 8)
        env = dict(self.env, PATH="", GIT_DIR=str(self.root / "other-checkout" / ".git"))
        args = ("--workers", "1", "--warmup", "198", "--statgrid-export", "none")
        first = self.run_cli("dynamix.stat", *args, env=env)
        self.assertEqual(first.returncode, 0, first.stderr)
        original_digest = hashlib.sha256(self.draws.read_bytes()).hexdigest()
        first, = self.records()
        self.assertEqual(first["environment"]["git_sha"], "unknown")
        self.assertEqual(first["environment"]["os"], sys.platform)
        self.assertTrue(first["environment"]["python"])
        self.assertIn("package_version", first["environment"])
        self.assertEqual(first["draw_input"], dict(path="synthetic.csv", sha256=original_digest, rows=200, columns=7))
        self.assertEqual((first["status"], first["exit_code"], first["work_units"]), ("success", 0, 2))
        self.assertEqual(first["selected_families"], ["Naive"])
        self.assertEqual(first["observed_families"], ["Naive"])
        self.assertGreater(first["stages"]["backtest"], 0)
        self.assertIsInstance(first["warning_count"], int)

        checkpoint, = (self.output / "Stats").glob("*.pkl")
        before = checkpoint.read_bytes()
        replacement = self.root / "replacement.csv"
        generate(replacement, 200, 10)
        replacement.replace(self.draws)
        resumed = self.run_cli("dynamix.stat", *args, "--resume", "latest", env=env)
        self.assertEqual(resumed.returncode, 1, resumed.stderr)
        self.assertIn("Start a fresh backtest without --resume", resumed.stderr)
        self.assertEqual(checkpoint.read_bytes(), before)
        original, refused = self.records()
        self.assertEqual(original, first)
        self.assertNotEqual(refused["attempt_id"], first["attempt_id"])
        self.assertEqual(refused["logical_run_id"], first["logical_run_id"])
        self.assertEqual(refused["failure"]["category"], "resume_refused")
        self.assertEqual(refused["exit_code"], 1)

    def test_legacy_load_failure_preserves_zero_exit_and_hides_bad_draw(self):
        self.draws.write_text("Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n2026-01-01,draw-value-sentinel,4,6,8,10,2,4\n",
                              encoding="utf-8")
        result = self.run_cli("dynamix.stat", "--workers", "1", env=dict(self.env, DYNAMIX_MODELS="legacy"))
        self.assertEqual(result.returncode, 0, result.stderr)
        failed, = self.records()
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["failure"]["category"], "input_load")
        self.assertEqual(failed["draw_input"]["sha256"], hashlib.sha256(self.draws.read_bytes()).hexdigest())
        self.assertEqual(failed["exit_code"], 0)

    def test_optimizer_consumes_grid_and_help_writes_no_record(self):
        module = "dynamix.entrypoints.orchestrator"
        result = self.run_cli(module, "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.records(), [])
        grid = make_synthetic_statgrid(SyntheticGridSpec())
        write_statgrid_run_shards(grid, self.output / "Reports" / "Exports" / "StatGrid" / "statgrid_20261221_211000_full")
        stat_output = self.root / "stat-output"
        split_env = dict(self.env, DYNAMIX_OUTPUT_DIR=str(stat_output))
        result = self.run_cli(module, "--optimizer", "greedy", "--max-tickets", "1", "--quiet", env=split_env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((stat_output / "Audits").exists())
        success, = self.records()
        self.assertEqual(success["status"], "success")
        self.assertIsNone(success["draw_input"]["sha256"])
        self.assertEqual(success["grid_input"]["rows"], len(grid))
        self.assertEqual(len(success["grid_input"]["sha256"]), 64)
        self.assertEqual(success["strategies"], ["greedy"])
        self.assertGreater(success["work_units"], 0)
        resume = self.run_cli(module, "--optimizer", "greedy", "--max-tickets", "1", "--quiet", "--resume", "latest")
        self.assertEqual(resume.returncode, 0, resume.stderr)
        first, resumed = self.records()
        self.assertEqual(first, success)
        self.assertEqual(resumed["logical_run_id"], first["logical_run_id"])
        self.assertNotEqual(resumed["attempt_id"], first["attempt_id"])
        self.assertGreater(first["work_units"], resumed["work_units"])

        rolling = self.run_cli(module, "--optimizer", "greedy", "--max-tickets", "1", "--quiet",
                               "--validation", "walk-forward", "--fold-train-size", "6", "--fold-eval-size", "3")
        self.assertEqual(rolling.returncode, 0, rolling.stderr)
        _, _, walkforward = self.records()
        self.assertEqual(walkforward["status"], "success")
        self.assertNotEqual(walkforward["logical_run_id"], first["logical_run_id"])
        self.assertGreater(walkforward["stages"]["fit"], 0)

    def test_optimizer_failure_preserves_exit_code_and_hides_supplied_id(self):
        result = self.run_cli("dynamix.entrypoints.orchestrator", "--run-id", "draw-value-sentinel")
        self.assertEqual(result.returncode, 1, result.stderr)
        failed, = self.records()
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["exit_code"], result.returncode)
        self.assertEqual(failed["failure"]["stage"], "load_grid")
        self.assertIsNone(failed["grid_input"]["rows"])

    def test_protected_backtest_observation_extracts_only_models_with_results(self):
        self.assertEqual(_observed_model_names({"GRU": {}, "naive-last": {"TS_1": 0.0}}), ["naive-last"])
