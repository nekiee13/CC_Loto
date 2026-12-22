import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from opt.opt_config import OptConfig
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards
from tests._util import chdir


ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ["--validation", "walk-forward", "--fold-train-size", "3", "--fold-eval-size", "2"]


def optimize_cli(cwd, *args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (ROOT / "src", ROOT))),
               DYNAMIX_OUTPUT_DIR=str(cwd / "Output"), DYNAMIX_MODEL_CACHE_DIR=str(cwd / "Cache"))
    return subprocess.run([sys.executable, "-m", "dynamix.entrypoints.orchestrator", *args],
                          cwd=cwd, env=env, capture_output=True, text=True, timeout=120)


class WalkForwardRefusals(unittest.TestCase):
    def test_refused_before_state_or_product_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            checkpoint = root / "existing" / "state.pkl.gz"
            checkpoint.parent.mkdir()
            checkpoint.write_bytes(b"synthetic unreadable checkpoint")
            def snapshot():
                return {p.relative_to(root): p.read_bytes() if p.is_file() else None for p in root.rglob("*")}
            for args, message, audited in (
                (["--resume", "latest"], "cannot resume", True),
                (["--resume", str(checkpoint)], "cannot resume", True),
                (["--resume", str(checkpoint.parent)], "cannot resume", True),
                (["--action", "forecast"], "requires --action optimize", False),
                (["--slice-mode", "pos"], "single-split|--slice-mode", False),
                (["--train-frac", "0.8"], "--train-frac", False),
                (["--eval-start-step", "1"], "single-split", True),
            ):
                with self.subTest(args=args):
                    before = snapshot()
                    with patch.dict(os.environ, {"DYNAMIX_DATA_FILE": str(root / "synthetic-missing.csv")}):
                        run = optimize_cli(root, *WINDOWS, *args)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertRegex(run.stderr, message)
                    after = snapshot()
                    if not audited:
                        self.assertEqual(after, before)
                        continue
                    added = after.keys() - before.keys()
                    audit_path, = (path for path in added if path.match("Output/Audits/*/audit.json"))
                    audit = json.loads(after[audit_path])
                    self.assertEqual(audit["status"], "failed")
                    self.assertEqual(audit["exit_code"], run.returncode)
                    self.assertEqual(audit["attempt_id"], audit_path.parent.name)
                    self.assertEqual(audit["failure"]["stage"], "setup")
                    allowed = {audit_path, *audit_path.parents} - before.keys() - {Path(".")}
                    self.assertEqual(added, allowed)
                    self.assertEqual({path: content for path, content in after.items() if path not in allowed}, before)

    def test_direct_config_and_cli_help(self):
        for kwargs in ({"action": "forecast"}, {"resume": "latest"}, {"resume": "my-run"},
                       {"train_end_step": 2}, {"fold_train_size": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                OptConfig(**dict(dict(validation="walk-forward", fold_train_size=3, fold_eval_size=2), **kwargs))
        with self.assertRaisesRegex(ValueError, "require --validation walk-forward"):
            OptConfig(fold_eval_size=2)
        with tempfile.TemporaryDirectory() as tmp:
            result = optimize_cli(Path(tmp), "--help")
            self.assertEqual(result.returncode, 0, result.stderr)
            for token in ("--validation", "--fold-train-size", "--fold-eval-size", "--resume none"):
                self.assertIn(token, " ".join(result.stdout.split()))


class WalkForwardIsolation(unittest.TestCase):
    def test_consumed_train_rows_at_truth_feature_and_control_boundaries(self):
        from dynamix.entrypoints import orchestrator as orch
        from opt import opt_engine
        from tests.optimization.test_walkforward_selection import two_candidates

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            cfg = OptConfig(validation="walk-forward", fold_train_size=3, fold_eval_size=2, optimizer="greedy",
                            max_tickets_per_draw=1, baseline_seeds=1, beam=3, quiet=True)
            grid = two_candidates()
            write_statgrid_run_shards(grid, cfg.exports_dir / "fixture")
            with patch.object(orch, "build_truth_history_tables", wraps=orch.build_truth_history_tables) as truth, \
                 patch.object(opt_engine, "compute_candidate_features_for_step",
                              wraps=opt_engine.compute_candidate_features_for_step) as features, \
                 patch.object(orch, "random_ticket_baseline", wraps=orch.random_ticket_baseline) as controls:
                orch._run_optimize(cfg)
            # Each selected step has its outcome columns zeroed. Fit calls retain
            # the real labels and their row multiplicity, even when a prior EVAL reenters TRAIN.
            fits = [call.args[0] for call in features.call_args_list if call.args[0].true.ne(0).any()]
            self.assertEqual([(df.dataset_index.unique().tolist(), len(df)) for df in fits],
                             [([i], 14) for i in (1, 2, 3, 3, 4, 5)])
            for fold, ids in enumerate(([1, 2, 3], [3, 4, 5])):
                consumed = truth.call_args_list[fold].kwargs["grid"]
                self.assertEqual(consumed.dataset_index.unique().tolist(), ids)
                expected = grid[grid.dataset_index.isin(ids)]
                control = controls.call_args_list[fold]
                outcomes = control.kwargs["eval_truth"]
                self.assertEqual(list(outcomes), [ids[-1] + 1, ids[-1] + 2])
                for event, vector in outcomes.items():
                    labels = grid.loc[grid.dataset_index == event].groupby("ts").true.first()
                    self.assertEqual(vector, tuple(labels.loc[cfg.ts_list]))
                pools = control.args[1]
                self.assertEqual(pools, {ts: expected[expected.ts == ts].true.tolist() for ts in cfg.ts_list})

    def test_real_cli_expanded_grid_and_isolated_second_fold(self):
        import pandas as pd
        from dynamix.webapp.optimize_results import latest_walkforward, latest_summary
        from tests.optimization.test_walkforward_selection import two_candidates

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            opt = root / "Output/Reports/Optimization"
            exports = root / "Output/Reports/Exports/StatGrid"
            frame = two_candidates()
            ids = [10, 20, 45, 80, 81, 120, 190]
            frame["dataset_index"] = frame.dataset_index.map(dict(enumerate(ids, start=1)))
            frame["rounding_ids"] = "1,2"
            write_statgrid_run_shards(frame, exports / "full")
            args = ["--optimizer", "all", "--max-tickets", "1", "--beam", "4", "--baseline-seeds", "2"]
            run = optimize_cli(root, *WINDOWS, *args)
            self.assertEqual(run.returncode, 0, run.stderr)
            for count in (0, 1, 2):
                self.assertIn(f"[OPT][walk-forward] progress: {count}/2", run.stdout)
            report_path = latest_walkforward(opt)
            report = json.loads(report_path.read_text())
            csv = pd.read_csv(report_path.with_suffix(".csv"))
            self.assertIsNone(latest_summary(opt))
            self.assertEqual(len(report["expanded_grid_sha256"]), 64)
            self.assertEqual(list(zip(csv.fold, csv.strategy)),
                             [(fold, s) for fold in (1, 2) for s in ("bandit", "greedy", "milp")])
            for i, fold in enumerate(report["folds"]):
                train, held = ids[2*i:2*i+3], ids[2*i+3:2*i+5]
                self.assertEqual(fold["train_draw_ids"], train)
                self.assertEqual(fold["truth_history_ids"], train)
                self.assertEqual(fold["eval_steps_dataset_index"], held)
                self.assertEqual((fold["fit_rows"], fold["baseline_pool_rows"]), (84, 84))
                summary = json.loads((opt / fold["summary_path"]).read_text())
                diag = pd.read_csv(opt / Path(fold["summary_path"]).parent / "Diagnostics/diagnostics_current.csv")
                for strategy, measured in diag.groupby("optimizer"):
                    self.assertEqual(measured.dataset_index.tolist(), held)
                    row, = [r for r in report["rows"] if r["strategy"] == strategy and r["fold"] == i + 1]
                    edge = measured.profit.sum() - fold["control"]["net_eur"]
                    self.assertEqual(row["edge_eur"], edge)
                    self.assertEqual(row["actual_tickets"], measured.tickets_count.sum())
                    self.assertEqual(row["edge_eur_ci_low"], summary["scoreboard"][strategy]["edge_eur_ci_low"])
                    self.assertEqual(row["edge_eur_ci_high"], summary["scoreboard"][strategy]["edge_eur_ci_high"])
                self.assertEqual(summary["results"]["bandit"]["rows"], 2)

            write_statgrid_run_shards(frame[frame.dataset_index.isin(ids[2:])], exports / "alone")
            run = optimize_cli(root, *WINDOWS, *args, "--run-id", "alone", "--resume", "none")
            self.assertEqual(run.returncode, 0, run.stderr)
            isolated = json.loads(latest_walkforward(opt).read_text())
            self.assertNotEqual(isolated["expanded_grid_sha256"], report["expanded_grid_sha256"])
            self.assertEqual(isolated["rows"], [dict(row, fold=1) for row in report["rows"] if row["fold"] == 2])

            run = optimize_cli(root, *WINDOWS, "--run-id", "full", "--optimizer", "evo", "--evo-pop-size", "2",
                               "--evo-generations", "1", "--baseline-seeds", "2", "--max-tickets", "1")
            self.assertEqual(run.returncode, 0, run.stderr)
            evo = json.loads(latest_walkforward(opt).read_text())
            self.assertEqual([row["strategy"] for row in evo["rows"]], ["evolutionary"] * 2)
            for fold in evo["folds"]:
                fit = json.loads((opt / fold["summary_path"]).read_text())["results"]["evolutionary"]
                self.assertEqual(fit["tuning_draw_ids"], fold["train_draw_ids"])

    def test_failure_retry_and_normal_forecast_attachment(self):
        from datetime import datetime
        from dynamix.entrypoints import orchestrator as orch
        from dynamix.webapp.optimize_results import latest_summary, latest_walkforward
        from opt.opt_state import _find_latest_opt_state_dir

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            normal = OptConfig(grid_run_id="fixture", optimizer="greedy", train_end_step=3,
                               max_tickets_per_draw=1, baseline_seeds=2, beam=3, quiet=True)
            grid = make_synthetic_statgrid(SyntheticGridSpec(n_steps=7))
            write_statgrid_run_shards(grid, normal.exports_dir / "fixture")
            orch._run_optimize(normal)
            state = _find_latest_opt_state_dir(normal)
            summary_path = latest_summary(normal.opt_dir)
            normal_bytes = summary_path.read_bytes()
            rolling = replace(normal, validation="walk-forward", train_end_step=None, fold_train_size=3,
                              fold_eval_size=2)
            original = orch._optimize_slice
            visited = []

            def fail_second(cfg, run_id, data, membership, *args, **kwargs):
                visited.append(membership["fold"])
                if visited == [1, 2]:
                    raise RuntimeError("injected fold-two failure")
                return original(cfg, run_id, data, membership, *args, **kwargs)

            def check_forecast():
                # Stage 2 live forecasting is outside U2. Substitute its unknown-truth
                # candidate grid, preserving Stage 3 state loading, refit, selection and writes.
                unknown = grid[grid.dataset_index == 7].assign(true=0, hit=0, abs_err=0.)
                with patch.object(orch, "_build_next_step_candidate_grid_via_stat",
                                  return_value=(unknown, 8, 7)):
                    orch._run_forecast(replace(normal, action="forecast", resume="latest"))
                self.assertEqual(_find_latest_opt_state_dir(normal), state)
                self.assertTrue(list(state.glob("*forecast*.json")))

            with patch.object(orch, "datetime", wraps=datetime) as clock:
                clock.now.return_value = datetime(2026, 1, 1)
                with patch.object(orch, "_optimize_slice", side_effect=fail_second):
                    with self.assertRaisesRegex(RuntimeError, "fold-two"):
                        orch._run_optimize(rolling)
                    self.assertIsNone(latest_walkforward(normal.opt_dir))
                    check_forecast()
                    orch._run_optimize(rolling)
                first = latest_walkforward(normal.opt_dir)
                orch._run_optimize(rolling)
                second = latest_walkforward(normal.opt_dir)
            self.assertEqual(visited, [1, 2, 1, 2])
            self.assertNotEqual(first, second)
            self.assertEqual(len(list((normal.opt_dir / "WalkForward").iterdir())), 3)
            self.assertEqual(json.loads(first.read_text())["rows"], json.loads(second.read_text())["rows"])
            self.assertEqual(summary_path.read_bytes(), normal_bytes)
            check_forecast()
            orch._run_optimize(replace(normal, resume=str(state / "state.pkl.gz")))
            self.assertEqual(latest_summary(normal.opt_dir), summary_path)
            import gzip
            import pickle
            checkpoint = state / "state.pkl.gz"
            legacy = pickle.loads(gzip.decompress(checkpoint.read_bytes()))
            del legacy["selection_policy"]
            old_bytes = gzip.compress(pickle.dumps(legacy))
            checkpoint.write_bytes(old_bytes)
            with self.assertRaisesRegex(ValueError, "legacy selection policy"):
                orch._run_optimize(replace(normal, resume=str(state)))
            self.assertEqual(checkpoint.read_bytes(), old_bytes)
            check_forecast()
            self.assertEqual(json.loads((state / "forecast.json").read_text())["attached_backtest_policy"],
                             "legacy_truth_assisted")
