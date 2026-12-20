import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from dynamix.demo import generate
from dynamix.webapp.runner import build_command


class CoverageProvenance(unittest.TestCase):
    def test_stat_facade_patches_reach_the_backtest_and_exporter(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        checkout = Path(__file__).resolve().parents[2]
        source = root / "synthetic.csv"
        generate(source, 200, 196)
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                   DYNAMIX_MODELS="naive", DYNAMIX_DATA_FILE=str(source),
                   DYNAMIX_MODEL_CACHE_DIR=str(root / "Cache"), DYNAMIX_OUTPUT_DIR=str(root / "Output"))
        script = """
import json
import pickle
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, sentinel
from dynamix import candidate_grid, stat

class FixedClock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 6, 1, 10, 0, 0, tzinfo=tz)

root = Path.cwd()
checkpoint_dir = root / "patched-checkpoints"
export_root = root / "patched-export"
run_id = "facade-compatibility"
with (
    patch.object(stat, "DEFAULT_STATS_DIR", checkpoint_dir),
    patch.object(stat, "EXPORT_ROOT_DIR", export_root),
    patch.object(stat, "_EXPLICIT_RUN_ID", run_id),
    patch.object(stat, "datetime", FixedClock),
    patch.object(stat, "MODEL_NAMES", ["naive-last"]),
    patch.object(stat, "_setup_stat_logging", return_value=root / "log-witness") as setup,
    patch.object(stat, "ProcessPoolExecutor") as pool,
):
    worker = pool.return_value.__enter__.return_value
    worker.map.side_effect = map
    stat.main()
    setup.assert_called_once_with(root / "Output" / "Logs")
    pool.assert_called_once_with(max_workers=2)
    assert worker.map.call_count == 2, worker.map.call_count

checkpoint, = checkpoint_dir.glob("*.pkl")
state = stat.load_checkpoint(checkpoint)
assert state["forecast_identity"]["models"] == ["naive-last"], state["forecast_identity"]
assert state["last_step"] == 199
schema = json.loads((export_root / run_id / "schema.json").read_bytes())
assert schema["created_at"] == "2026-06-01T10:00:00", schema
assert "naive_frequency_seed" not in schema

assert stat.DartCore is candidate_grid.DartCore
segments = [{"input_csv_sha256": "0" * 64}]
for enabled, skipped in ((False, ["GRU"]), (True, [])):
    with (
        patch.object(stat, "MODEL_NAMES", ["GRU"]),
        patch.object(stat, "DartCore", sentinel.replacement),
        patch.object(stat, "HAS_DARTS_CORE", enabled),
        patch.object(stat.C, "STATS_ENABLE_DARTS", True),
        patch.object(stat.C, "DARTS_ENABLED", True),
    ):
        assert candidate_grid.DartCore is not sentinel.replacement
        exporter = stat.CandidateGridExporter(export_root, f"darts-{enabled}", 2)
        exporter.publish_coverage(segments)
    coverage = json.loads((exporter.export_dir / "coverage.json").read_bytes())
    assert coverage["skipped_models"] == skipped, coverage

mode = next(iter(stat.RoundingMode))
fixture = pickle.dumps({"mode": mode}, protocol=0)
global_name = f"c{type(mode).__module__}\\nRoundingMode\\n".encode()
assert global_name in fixture
for module in ("__main__", "stat", "dynamix.stat"):
    path = root / f"synthetic-{module}.pkl"
    path.write_bytes(fixture.replace(global_name, f"c{module}\\nRoundingMode\\n".encode()))
    assert stat.load_checkpoint(path)["mode"] is mode, module
"""
        child = subprocess.run(
            [sys.executable, "-c", script, "--warmup", "198", "--workers", "2"],
            cwd=root, env=env, capture_output=True, timeout=90, text=True, errors="replace",
        )
        self.assertEqual(child.returncode, 0, (child.stdout + child.stderr)[-4000:])

    def test_latest_recovers_from_a_refused_save_after_a_shorter_fresh_run(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        checkout = Path(__file__).resolve().parents[2]
        fixture = root / "synthetic.csv"
        generate(fixture, 203, 196)
        lines = fixture.read_bytes().splitlines(keepends=True)
        seed_legacy = """
import sys
from dynamix import stat
identity = {"models": stat.MODEL_NAMES, "warmup": 198, "frequency_seed": stat.naive_seed()}
lower, higher = map(int, sys.argv[1:])
_, _, draws = stat.DU.load_lottery_data(record_input_digest=True)
segment = stat.training_segment(draws.sort_index(), [], 198)
segment["last_step"] = lower
stat.save_checkpoint(stat.DEFAULT_STATS_DIR, lower, {
    "last_step": lower, "forecast_identity": identity, "training_segments": [segment],
})
stat.save_checkpoint(stat.DEFAULT_STATS_DIR, higher, {"last_step": higher, "forecast_identity": identity})
"""
        interrupt_run = """
import sys
from dynamix import stat
remaining = int(sys.argv.pop(1))
original = stat.collect_model_forecasts_for_step
def collect(**kwargs):
    global remaining
    if not remaining:
        raise KeyboardInterrupt()
    remaining -= 1
    return original(**kwargs)
stat.collect_model_forecasts_for_step = collect
stat.main()
"""
        report_paths = """
import sys
from dynamix.entrypoints import stat_report
for option in sys.argv[1:]:
    print(stat_report._resolve_checkpoint_path(option).name)
"""
        for label, stop_after, first_save in (("completed", None, 199), ("interrupted", 1, 198),
                                               ("interrupted before first forecast", 0, 197)):
            with self.subTest(fresh_run=label):
                work = root / str(first_save)
                work.mkdir()
                source = work / "draws.csv"
                output = work / "Output"
                stats = output / "Stats"
                env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                           DYNAMIX_MODELS="naive", DYNAMIX_DATA_FILE=str(source),
                           DYNAMIX_MODEL_CACHE_DIR=str(work / "Cache"), DYNAMIX_OUTPUT_DIR=str(output))

                def run(cmd, expected=0):
                    child = subprocess.run(cmd, cwd=work, env=env, capture_output=True,
                                           timeout=120, text=True, errors="replace")
                    self.assertEqual(child.returncode, expected, (child.stdout + child.stderr)[-4000:])
                    return child

                source.write_bytes(b"".join(lines[:201]))
                run([sys.executable, "-c", seed_legacy, str(first_save), "214"])
                same_step = stats / f"stats_checkpoint_step_{first_save}.pkl"
                high = stats / "stats_checkpoint_step_214.pkl"
                os.utime(same_step, (1_700_000_000, 1_700_000_000))
                os.utime(high, (1_700_000_001, 1_700_000_001))
                old = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (same_step, high)}
                flags = ["--warmup", "198", "--workers", "1"]
                gui = [*build_command("train_incremental"), *flags]
                refused = run(gui, expected=1)
                self.assertIn(high.name, refused.stderr)
                self.assertIn("verifiable draw history", refused.stderr)

                fresh = [sys.executable, "-m", "dynamix.stat"] if stop_after is None else [
                    sys.executable, "-c", interrupt_run, str(stop_after)]
                result = run([*fresh, *flags, "--statgrid-export", "none"])
                if stop_after is not None:
                    self.assertIn("KeyboardInterrupt detected", result.stdout)
                self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns) for path in old}, old)
                recent, = set(stats.glob("*.pkl")) - old.keys()
                self.assertTrue(recent.name.startswith(f"stats_checkpoint_step_{first_save}_"), recent)
                paths = run([sys.executable, "-c", report_paths, "latest", str(first_save), str(same_step)])
                self.assertEqual(paths.stdout.splitlines(), [recent.name, recent.name, same_step.name])

                source.write_bytes(b"".join(lines[:203]))
                resumed = run(gui)
                self.assertIn(f"Selected backtest checkpoint: {recent.resolve()}", resumed.stdout + resumed.stderr)
                self.assertIn(f"dataset index {first_save + 1}", resumed.stdout + resumed.stderr)
                resumed_path, = set(stats.glob("*.pkl")) - old.keys() - {recent}
                self.assertEqual(resumed_path.name, recent.name.replace(f"step_{first_save}_", "step_201_"))
                self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns) for path in old}, old)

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

        same_draws = source.read_bytes()
        reformatted = (same_draws.replace(b"\r\n", b"\n") if b"\r\n" in same_draws
                       else same_draws.replace(b"\n", b"\r\n"))
        source.write_bytes(reformatted)
        log = run("dynamix.stat", "--warmup", "198", "--resume", "latest", "--statgrid-export", "none")
        self.assertIn("All steps already completed", log)

        # Try the GUI Train page's default resume with a correction to a completed checkpoint.
        corrected = lines[:205]
        corrected[2] = corrected[2].split(b",", 1)[0] + b"," + corrected[3].split(b",", 1)[1]
        self.assertNotEqual(corrected[2], lines[2])

        def artifact_snapshot():
            return {path: path.read_bytes() if path.is_file() else None
                    for directory in (output / "Stats", output / "Reports") for path in directory.rglob("*")}

        def log_snapshot():
            return {path: path.read_bytes() for path in (output / "Logs").glob("stat_*.log")}

        before = artifact_snapshot()
        names = {path.name for path in before}
        self.assertTrue(any(name.endswith(".pkl") for name in names))
        self.assertTrue(any(name.endswith(".csv.gz") for name in names))
        self.assertTrue({"schema.json", "manifest.jsonl", "coverage.json"}.issubset(names))
        cmd = build_command("train_incremental")
        for label, rejected in (("completed with correction", corrected), ("truncated below warmup", lines[:180])):
            with self.subTest(history=label):
                source.write_bytes(b"".join(rejected))
                logs_before = log_snapshot()
                child = subprocess.run([*cmd, "--warmup", "198", "--workers", "1"], cwd=root, env=env,
                                       capture_output=True, timeout=120, text=True, errors="replace")
                self.assertEqual(child.returncode, 1, child.stdout + child.stderr)
                self.assertIn("past draws changed since the checkpoint", child.stderr)
                self.assertIn("Start a fresh backtest without --resume", child.stderr)
                self.assertNotIn("All steps already completed", child.stdout + child.stderr)
                self.assertEqual(artifact_snapshot(), before)
                self.assertNotEqual(log_snapshot(), logs_before)

        source.write_bytes(b"".join(lines[:209]))
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        full, _ = stat("--resume", "latest", "--statgrid-export", "full", "--statgrid-dedupe")
        plan = json.loads((full / "coverage.json").read_bytes())
        self.assertEqual(plan["events"], list(range(198, 208)))
        self.assertEqual(plan["input_csv_sha256"], digest)
        history = plan["training_segments"]
        self.assertEqual([(s["first_step"], s["last_step"]) for s in history],
                         [(198, 199), (200, 203), (204, 207)])
        self.assertEqual(history[-1]["relationship"], "added draws")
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
