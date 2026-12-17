"""Exercise the installed, offline three-stage public workflow from a fresh directory."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

import pandas as pd

from opt.opt_config import OptConfig
from opt.opt_data import compute_grid_fingerprint, load_statgrid_run


GOLDEN = Path(__file__).resolve().parents[1] / "contract/golden/naive/origin.json"


class NaiveDemo(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = dict(os.environ, DYNAMIX_MODELS="naive", DYNAMIX_NAIVE_SEED="42",
                        DYNAMIX_OUTPUT_DIR=str(self.root / "Output"),
                        DYNAMIX_MODEL_CACHE_DIR=str(self.root / "cache"),
                        DYNAMIX_DATA_FILE=str(self.root / "demo.csv"))

    def run_module(self, module, *args, success=True):
        proc = subprocess.run([sys.executable, "-m", module, *args], cwd=self.root, env=self.env,
                              capture_output=True, text=True, errors="replace", timeout=90)
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode == 0, success, output)
        return output

    def export(self, workers, *extra):
        self.run_module("dynamix.stat", "--warmup", "194", "--workers", str(workers), *extra)
        parent = Path(self.env["DYNAMIX_OUTPUT_DIR"]) / "Reports/Exports/StatGrid"
        run, = parent.iterdir()
        schema = json.loads((run / "schema.json").read_text())
        self.assertEqual(schema["schema_version"], "1.1")
        self.assertEqual(schema["dedupe"], "--statgrid-dedupe" in extra)
        return run, load_statgrid_run(OptConfig(), str(run))

    def assert_origin(self, run, frame):
        fixture = json.loads(GOLDEN.read_text())
        rows = frame[frame.dataset_index == 194]
        expected = []
        for pos, ts in enumerate(fixture["series"]):
            for model in ("naive-last", "naive-freq"):
                kind = model.split("-")[1]
                for rid in fixture["rounding_ids"]:
                    expected.append((ts, model, rid, fixture[model][pos], fixture[model][pos],
                                     fixture["truth"][pos], fixture[kind + "_hit"][pos],
                                     fixture[kind + "_error"][pos]))
        cols = ["ts", "model", "rounding_id", "pred", "rounded", "true", "hit", "abs_err"]
        self.assertEqual(list(rows[cols].itertuples(index=False, name=None)), expected)
        for key in ("dataset_index", "step_num", "step_label", "step_date", "window_rounds",
                    "index_mode", "export_mode"):
            self.assertEqual(set(rows[key]), {fixture[key]})
        self.assertEqual(set(frame.run_id), {run.name})

    def optimize(self, run):
        self.run_module("dynamix.entrypoints.orchestrator", "--run-id", run.name, "--optimizer", "greedy",
                        "--slice-mode", "index", "--train-end-step", "197", "--eval-start-step", "198",
                        "--eval-end-step", "199", "--max-tickets", "1", "--shortlist-m", "2",
                        "--beam", "8", "--baseline-seeds", "3", "--resume", "none")
        summary = json.loads((self.root / "Output/Reports/Optimization/summary_current.json").read_text())
        return summary

    def install_offline_guard(self):
        # Apply the network guard in each real subprocess, including spawned workers.
        guard = self.root / "offline"
        guard.mkdir()
        attempted = guard / "network-attempt"
        (guard / "sitecustomize.py").write_text(
            "import socket, sys\n"
            "def offline(event, args):\n"
            "    # Python 3.14 uses local Unix IPC to reach the worker forkserver.\n"
            "    external_connect = event == 'socket.connect' and args[0].family != getattr(socket, 'AF_UNIX', None)\n"
            "    if event == 'socket.getaddrinfo' or external_connect:\n"
            f"        with open({str(attempted)!r}, 'a') as log:\n"
            "            log.write(event + '\\n')\n"
            "        raise RuntimeError('Offline demo attempted network access')\n"
            "sys.addaudithook(offline)\n", encoding="utf-8"
        )
        self.env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(guard), self.env.get("PYTHONPATH"))))
        return attempted

    def test_offline_guard_detects_ip_connection_and_name_lookup(self):
        attempted = self.install_offline_guard()
        for expression, expected in (
            ("socket.socket(socket.AF_INET).connect(('127.0.0.1', 1))", "socket.connect"),
            ("socket.getaddrinfo('localhost', 80)", "socket.getaddrinfo"),
        ):
            with self.subTest(event=expected):
                result = subprocess.run([sys.executable, "-c", f"import socket; {expression}"],
                                        env=self.env, cwd=self.root, capture_output=True,
                                        text=True, errors="replace", timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Offline demo attempted network access", result.stderr)
                self.assertEqual(attempted.read_text(encoding="utf-8").splitlines()[-1], expected)

    def test_demo_to_summary(self):
        started = time.monotonic()
        attempted = self.install_offline_guard()
        self.run_module("dynamix.demo", "--output", "demo.csv", "--seed", "42", "--draws", "200")
        with (self.root / "demo.csv").open() as stream:
            history = list(csv.DictReader(stream))
        self.assertEqual(len(history), 200)
        forecast = self.run_module("dynamix.entrypoints.run_cli", "--horizon", "1")
        lines = [line for line in forecast.splitlines() if "| naive-" in line]
        self.assertEqual(len(lines), 2, forecast)
        last = [cell.strip() for cell in lines[0].strip("|").split("|")]
        self.assertEqual(last[:2], ["naive-last", "t+1"])
        self.assertEqual(list(map(int, last[2:])), [int(history[-1][f"TS_{i}"]) for i in range(1, 8)])
        self.assertEqual([int(v) for v in lines[1].strip("|").split("|")[2:]], [13, 13, 17, 29, 48, 1, 9])
        run, grid = self.export(1)
        self.assert_origin(run, grid)
        self.assertEqual(grid.groupby("dataset_index").size().to_dict(), dict.fromkeys(range(194, 200), 98))
        for row in grid[grid.model == "naive-last"].itertuples():
            self.assertEqual(row.pred, int(history[row.dataset_index - 1][row.ts]))
        summary = self.optimize(run)
        self.assertFalse(attempted.exists(), "A stage attempted network access during the offline demo")
        self.assertEqual(summary["grid_run_id"], run.name)
        self.assertEqual(summary["grid_fingerprint"], compute_grid_fingerprint(grid, OptConfig().ts_list))
        self.assertEqual(summary["slice"]["eval_steps_dataset_index"], [198, 199])
        self.assertEqual(summary["results"]["greedy"]["rows"], 2)
        board = summary["scoreboard"]
        control = board["naive_greedy"]
        self.assertEqual(control["role"], "descriptive_control")
        self.assertEqual(control["settings"]["naive_frequency_seed"], 42)
        self.assertEqual(control["net_eur"], board["greedy"]["net_eur"])
        self.assertEqual(board["greedy"]["naive_comparison"], "tied")
        self.assertEqual(control["cost_eur"], 4)
        self.assertEqual([d["dataset_index"] for d in control["draws"]], [198, 199])
        print(f"U13 demo E2E including child processes: {time.monotonic() - started:.3f}s", flush=True)

    def test_compressed_workers_and_checkpoint_identity(self):
        self.run_module("dynamix.demo", "--output", "demo.csv")
        first, plain = self.export(1)
        self.env["DYNAMIX_OUTPUT_DIR"] = str(self.root / "repeat")
        second, compressed = self.export(2, "--statgrid-dedupe")
        self.assert_origin(second, compressed)
        pd.testing.assert_frame_equal(plain.drop(columns="run_id"), compressed.drop(columns="run_id"))
        for key, value in (("DYNAMIX_NAIVE_SEED", "43"), ("DYNAMIX_MODELS", "naive-last")):
            saved = self.env[key]
            self.env[key] = value
            output = self.run_module("dynamix.stat", "--warmup", "194", "--workers", "1",
                                     "--statgrid-export", "none", "--resume", "199", success=False)
            self.assertIn("Checkpoint model selection, seed or warmup differs", output)
            self.env[key] = saved

    def test_single_target_and_next_step_without_optional_backends(self):
        self.run_module("dynamix.demo", "--output", "demo.csv")
        single = self.run_module("dynamix.entrypoints.run_cli", "--target", "TS_4", "--horizon", "2")
        cells = [[c.strip() for c in line.strip("|").split("|")] for line in single.splitlines()
                 if "| naive-" in line]
        self.assertEqual(cells, [["naive-last", "t+1", "30"], ["naive-last", "t+2", "30"],
                                 ["naive-freq", "t+1", "29"], ["naive-freq", "t+2", "48"]])
        code = """
import sys
from opt.opt_config import OptConfig
from dynamix.entrypoints.orchestrator import _build_next_step_candidate_grid_via_stat
grid, index, length = _build_next_step_candidate_grid_via_stat(cfg=OptConfig())
assert length == index == 200 and len(grid) == 98
assert grid.loc[(grid.model == 'naive-last') & (grid.ts == 'TS_4'), 'pred'].tolist() == [30] * 7
assert grid.loc[(grid.model == 'naive-freq') & (grid.ts == 'TS_4'), 'pred'].tolist() == [29] * 7
for module in ('torch', 'darts', 'chaospy', 'dynamix.dynamix_core', 'dynamix.pce_narx', 'dynamix.darts_core'):
    assert module not in sys.modules, module
"""
        child = subprocess.run([sys.executable, "-c", code], cwd=self.root, env=self.env,
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(child.returncode, 0, child.stderr)

    def test_explicit_missing_and_short_files(self):
        self.run_module("dynamix.demo", "--output", "DATA.csv")
        for reason in ("Configured DYNAMIX_DATA_FILE", "require at least 200"):
            if reason.startswith("require"):
                self.run_module("dynamix.demo", "--output", "demo.csv", "--draws", "12")
            output = self.run_module("dynamix.entrypoints.run_cli", success=False)
            self.assertIn(reason, output)
            self.assertNotIn("[Batch Forecast Matrix]", output)

    def test_held_out_truth_scores_frozen_predictions_and_portfolio(self):
        self.run_module("dynamix.demo", "--output", "demo.csv")
        first, grid = self.export(1)
        original = self.optimize(first)
        diag_path = self.root / "Output/Reports/Optimization/Diagnostics/diagnostics_current.csv"
        before = pd.read_csv(diag_path).iloc[-1]
        source = self.root / "demo.csv"
        lines = source.read_text().splitlines()
        # Copy the preceding draw into the held-out outcome. The date remains chronological.
        lines[-1] = lines[-1].split(",")[0] + "," + lines[-2].split(",", 1)[1]
        source.write_text("\n".join(lines) + "\n")
        self.root = self.root / "swapped"
        self.root.mkdir()
        self.env["DYNAMIX_OUTPUT_DIR"] = str(self.root / "Output")
        second, swapped = self.export(1)
        cols = ["dataset_index", "ts", "model", "rounding_id", "pred", "rounded"]
        pd.testing.assert_frame_equal(grid[cols], swapped[cols])
        self.assertFalse(grid["hit"].equals(swapped["hit"]))
        replay = self.optimize(second)
        before_control = original['scoreboard']['naive_greedy']['draws'][-1]
        after_control = replay['scoreboard']['naive_greedy']['draws'][-1]
        self.assertEqual(before_control['tickets'], after_control['tickets'])
        self.assertNotEqual(before_control['hits'], after_control['hits'])
        after = pd.read_csv(self.root / "Output/Reports/Optimization/Diagnostics/diagnostics_current.csv").iloc[-1]
        self.assertEqual(before.tickets, after.tickets)
        self.assertEqual(before.q_any, after.q_any)
        self.assertNotEqual(before.realized_max_hits, after.realized_max_hits)

    def test_one_model_resume_appends_one_origin(self):
        self.env["DYNAMIX_MODELS"] = "naive-last"
        self.run_module("dynamix.demo", "--output", "demo.csv")
        first, grid = self.export(1)
        self.assertEqual(grid.groupby("dataset_index").size().tolist(), [49] * 6)
        self.assertEqual(set(grid.model), {"naive-last"})
        self.run_module("dynamix.demo", "--output", "longer.csv", "--draws", "201")
        before = (self.root / "demo.csv").read_bytes()
        self.assertTrue((self.root / "longer.csv").read_bytes().startswith(before))
        self.env["DYNAMIX_DATA_FILE"] = str(self.root / "longer.csv")
        self.run_module("dynamix.stat", "--warmup", "194", "--workers", "2", "--resume", "199",
                        "--statgrid-dedupe")
        following, = [p for p in first.parent.iterdir() if p != first]
        extension = load_statgrid_run(OptConfig(), str(following))
        self.assertEqual(set(extension.dataset_index), {200})
        self.assertEqual(len(extension), 49)
        self.assertEqual(extension.pred.iloc[::7].tolist(), [5, 8, 22, 30, 48, 3, 4])
