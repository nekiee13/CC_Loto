from contextlib import ExitStack
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from opt.opt_config import OptConfig
from tests._builders import write_statgrid_run_shards
from tests._util import chdir


class SeedSensitivity(unittest.TestCase):
    def test_changing_only_control_seed_cannot_change_strategy_variance(self):
        from dynamix.entrypoints import orchestrator as orch
        from tests.optimization.test_walkforward_selection import two_candidates

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            cfg = OptConfig(optimizer="bandit", train_end_step=3, seed_check=2, seed=123,
                            max_tickets_per_draw=1, baseline_seeds=2, quiet=True)
            write_statgrid_run_shards(two_candidates(), cfg.exports_dir / "fixture")
            simulate = orch.random_ticket_baseline
            reports = []
            for control_seed in (123, 124):
                def control(*args, **kwargs):
                    return simulate(*args, **dict(kwargs, seed=control_seed))
                with patch.object(orch, "random_ticket_baseline", side_effect=control):
                    orch._run_optimize(replace(cfg, opt_run_id=f"fixed_strategy_{control_seed}"))
                reports.append(json.loads((cfg.opt_dir / "summary_current.json").read_text()))
            self.assertEqual([r["baseline"]["net_eur"] for r in reports], [52012., 4042.])
            self.assertNotEqual(reports[0]["scoreboard"]["bandit"]["edge_eur"],
                                reports[1]["scoreboard"]["bandit"]["edge_eur"])
            self.assertEqual(reports[0]["seed_sensitivity"], reports[1]["seed_sensitivity"])
            self.assertEqual(reports[0]["seed_sensitivity"]["strategies"]["bandit"]["variance_eur2"], 0.)

    def test_seed_gate_flip_is_visible_even_when_net_is_constant(self):
        import pandas as pd
        from opt.opt_diagnostics import build_strategy_scoreboard
        from opt.opt_seed_check import summarize_seed_check
        cfg = OptConfig(validation="walk-forward", fold_train_size=40, fold_eval_size=40,
                        optimizer="bandit", seed_check=2)
        slices = []
        for fold in (1, 2):
            held = list(range(40 * fold, 40 * fold + 40))
            samples = []
            for seed, q in [(123, .975), (124, .75)]:
                # Synthetic portfolio probabilities. Feed actual observations to the U1 bootstrap
                # and calibration producers, retaining the primary control and bootstrap seed.
                data = [dict(dataset_index=draw, optimizer="bandit", tickets_count=1, q_any=q,
                             hit_threshold=3, profit=8. if i < 39 else -2., success_ge_H=int(i < 39))
                        for i, draw in enumerate(held)]
                board = build_strategy_scoreboard(pd.DataFrame(data), baseline=dict(net_eur=-40.,
                                                  n_tickets=1, draws=40, observations=[dict(dataset_index=i, profit=-1) for i in held]), seed=123, eval_steps=held)
                metric = board["bandit"]
                metric.pop("planned_draws")
                samples.append(dict(seed=seed, net_eur=metric["net_eur"], fold_metrics=metric, reason=None))
            slices.append((fold, 40, {"bandit": samples}))
        detail = summarize_seed_check(cfg, slices)["strategies"]["bandit"]
        self.assertEqual(detail["status"], "within_threshold")
        self.assertTrue(detail["eligibility_flipped"])
        self.assertEqual(detail["gate_flips"], dict(ci_majority=[], calibration=[124], stability=[]))
        self.assertEqual([o["eligible"] for o in detail["observations"]], [True, False])

    def test_population_variance_units_boundary_and_control_invariance(self):
        from opt.opt_seed_check import summarize_seed_check
        cfg = OptConfig(optimizer="bandit", seed_check=2)
        def summarize(nets, draws):
            entries = [dict(seed=s, net_eur=v, reason=None) for s,v in zip([123,124], nets)]
            return summarize_seed_check(cfg, [(1, draws, {"bandit": entries})])["strategies"]["bandit"]
        at = summarize([-2., 6.], 80)
        self.assertEqual((at["variance_eur2"], at["sd_eur_per_draw"], at["status"]),
                         (16., .05, "within_threshold"))
        self.assertEqual(at["variance_eur2_per_draw2"], 16 / 80**2)
        self.assertEqual(summarize([-2., 6.], 79)["status"], "SEED_SENSITIVE")
        # If differing controls (-2 and -8) had entered this calculation, the variance would be 9.
        self.assertEqual(summarize([0., 0.], 80)["variance_eur2"], 0.)
        self.assertIsNone(summarize([0., None], 80)["variance_eur2"])
        self.assertIsNone(at["eligibility_flipped"])

    def test_partial_seed_cannot_compete_with_complete_two_fold_total(self):
        from opt.opt_seed_check import summarize_seed_check

        cfg = OptConfig(validation="walk-forward", fold_train_size=3, fold_eval_size=2,
                        optimizer="bandit", seed=123, seed_check=2)
        complete = dict(seed=123, net_eur=1., reason=None)
        failed = dict(seed=124, net_eur=None, reason="replica failed")
        recovered = dict(seed=124, net_eur=1., reason=None)
        folds = [(1, 2, {"bandit": [complete, failed]}), (2, 2, {"bandit": [complete, recovered]})]
        detail = summarize_seed_check(cfg, folds)["strategies"]["bandit"]
        self.assertEqual(detail["status"], "incomplete")
        self.assertEqual(detail["completed_count"], cfg.seed_check - 1)
        primary, partial = detail["observations"]
        self.assertEqual((primary["seed"], primary["net_eur"]), (123, 2.))
        self.assertEqual(partial["seed"], 124)
        self.assertIsNone(partial["net_eur"])
        self.assertEqual([fold["net_eur"] for fold in partial["folds"]], [None, 1.])
        for field in ("variance_eur2", "variance_eur2_per_draw2", "sd_eur_per_draw", "eligibility_flipped"):
            self.assertIsNone(detail[field], field)

    def test_seed_config_and_help(self):
        from tests.integration.test_walkforward_cli import optimize_cli
        base = OptConfig()
        for value in (0, 1, -2, 33, 2.5, True, "2"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "seed-check"):
                replace(base, seed_check=value)
        for changes in (dict(seed=-1), dict(seed=2**32-1), dict(action="forecast")):
            with self.assertRaisesRegex(ValueError, "seed-check"):
                replace(base, seed_check=2, **changes)
        self.assertEqual(replace(base, seed_check=32, seed=2**32-32).config_identity(), base.config_identity())
        with tempfile.TemporaryDirectory() as tmp:
            help_text = optimize_cli(Path(tmp), "--help")
            self.assertEqual(help_text.returncode, 0)
            self.assertIn("consecutive strategy seeds", help_text.stdout)
            bad = optimize_cli(Path(tmp), "--seed-check", "2.5")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("--seed-check", bad.stderr)

    def test_cli_walkforward_all_and_explicit_evo(self):
        from tests.integration.test_walkforward_cli import optimize_cli, WINDOWS
        from tests.optimization.test_walkforward_selection import two_candidates
        from dynamix.webapp.optimize_results import latest_walkforward, latest_summary
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "Output/Reports"
            write_statgrid_run_shards(two_candidates(), reports / "Exports/StatGrid/fixture")
            for selection, name in (("all", "bandit"), ("evo", "evolutionary")):
                cmd = optimize_cli(root, *WINDOWS, "--optimizer", selection, "--seed-check", "2",
                                   "--max-tickets", "1", "--beam", "4", "--baseline-seeds", "2",
                                   "--evo-pop-size", "2", "--evo-generations", "1")
                self.assertEqual(cmd.returncode, 0, cmd.stderr)
                path = latest_walkforward(reports/"Optimization")
                report = json.loads(path.read_text())
                block = report["seed_sensitivity"]
                result = block["strategies"][name]
                self.assertEqual(block["seeds"], [123, 124])
                self.assertEqual(result["completed_count"], 2)
                primary, other = result["observations"]
                net = sum(r["net_eur"] for r in report["rows"] if r["strategy"] == name)
                self.assertEqual(primary["net_eur"], net)
                self.assertEqual(primary["net_eur_per_draw"], net/4)
                self.assertEqual(other["net_eur"], sum(f["net_eur"] for f in other["folds"]))
                self.assertEqual(result["variance_eur2"], ((net-other["net_eur"])/2)**2)
                self.assertEqual(result["eligibility_flipped"], primary["eligible"] != other["eligible"])
                if selection == "all":
                    for det in ("greedy", "milp"):
                        self.assertEqual(block["strategies"][det]["status"], "not_applicable")
                        self.assertIsNone(block["strategies"][det]["variance_eur2"])
                self.assertIsNone(latest_summary(path.parent))

    def test_explicit_milp_seed_check_runs_one_primary_selection_per_draw(self):
        from dynamix.entrypoints import orchestrator as orch
        from opt import opt_strategies
        from tests.optimization.test_walkforward_selection import two_candidates

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)), ExitStack() as stack:
            cfg = OptConfig(train_end_step=3, optimizer="milp", seed_check=3, max_tickets_per_draw=1,
                            baseline_seeds=2, beam=4, quiet=True)
            write_statgrid_run_shards(two_candidates(), cfg.exports_dir / "fixture")
            select = stack.enter_context(patch.object(opt_strategies, "select_milp_sum_q",
                                                      wraps=opt_strategies.select_milp_sum_q))
            if opt_strategies.HAS_PULP:
                solver = stack.enter_context(patch.object(opt_strategies.pulp, "PULP_CBC_CMD",
                                                          wraps=opt_strategies.pulp.PULP_CBC_CMD))
            orch._run_optimize(cfg)
            self.assertEqual(select.call_count, 4)
            if opt_strategies.HAS_PULP:
                self.assertEqual(solver.call_count, 4)
            report = json.loads((cfg.opt_dir / "summary_current.json").read_text())
            detail = report["seed_sensitivity"]["strategies"]["milp"]
            self.assertEqual((detail["status"], detail["completed_count"]), ("not_applicable", 0))
            self.assertIsNone(detail["variance_eur2"])

    def test_single_split_diagnostic_failure_retry_resume_and_fallback(self):
        from dynamix.entrypoints import orchestrator as orch
        from dynamix.webapp.optimize_results import latest_summary
        from opt import opt_strategies, opt_seed_check
        from opt.opt_state import _find_latest_opt_state_dir
        from tests.optimization.test_walkforward_selection import two_candidates
        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            cfg = OptConfig(train_end_step=3, optimizer="all", seed_check=2, max_tickets_per_draw=1,
                            baseline_seeds=2, beam=4, quiet=True)
            grid = two_candidates()
            write_statgrid_run_shards(grid, cfg.exports_dir / "fixture")
            with patch.object(opt_strategies, "HAS_PULP", False), \
                 patch.object(orch, "run_milp", wraps=orch.run_milp) as milp, \
                 patch.object(orch, "run_greedy", wraps=orch.run_greedy) as greedy, \
                 patch.object(opt_seed_check, "run_bandit", side_effect=RuntimeError("replica unavailable")):
                orch._run_optimize(cfg)
                self.assertEqual((milp.call_count, greedy.call_count), (1, 1))
            summary_path = latest_summary(cfg.opt_dir)
            failed = json.loads(summary_path.read_text())
            self.assertIn("fell back", failed["results"]["milp"]["note"])
            state = _find_latest_opt_state_dir(cfg)
            detail = failed["seed_sensitivity"]["strategies"]["bandit"]
            self.assertEqual((detail["status"], detail["completed_count"]), ("incomplete", 1))
            self.assertIn("replica unavailable", detail["observations"][1]["folds"][0]["reason"])
            orch._run_optimize(replace(cfg, resume=str(state/"state.pkl.gz")))
            recovered = json.loads(summary_path.read_text())
            self.assertEqual(recovered["scoreboard"], failed["scoreboard"])
            self.assertEqual(recovered["seed_sensitivity"]["strategies"]["bandit"]["completed_count"], 2)
            self.assertEqual(list(cfg.state_dir.iterdir()), [state])
            unknown = grid[grid.dataset_index == 7].assign(true=0, hit=0, abs_err=0.)
            with patch.object(orch, "_build_next_step_candidate_grid_via_stat", return_value=(unknown,8,7)):
                orch._run_forecast(replace(cfg, action="forecast", resume="latest", seed_check=None))
            self.assertTrue((state/"forecast.json").exists())
            self.assertEqual(_find_latest_opt_state_dir(cfg), state)
            from opt.opt_state import _load_state_from_path, save_state
            checkpoint = state / "state.pkl.gz"
            legacy = _load_state_from_path(checkpoint)
            del legacy["config_identity"]["comparator_version"]
            save_state(cfg, state.name, legacy)
            for target in ("latest", str(checkpoint)):
                with self.assertRaisesRegex(RuntimeError, "comparator version changed.*--resume none"):
                    orch._run_optimize(replace(cfg, resume=target))
            expected = json.loads((state / "forecast.json").read_text())["tickets"]
            with patch.object(orch, "_build_next_step_candidate_grid_via_stat", return_value=(unknown,8,7)):
                orch._run_forecast(replace(cfg, action="forecast", resume="latest", seed_check=None))
                self.assertEqual(json.loads((state / "forecast.json").read_text())["tickets"], expected)
                legacy["config_identity"]["ticket_cost_eur"] = 99
                save_state(cfg, state.name, legacy)
                with self.assertRaisesRegex(RuntimeError, "config identity mismatch"):
                    orch._run_forecast(replace(cfg, action="forecast", resume="latest", seed_check=None))

    def test_seed_replay_requires_complete_comparable_draws_and_preserves_later_seeds(self):
        from opt import opt_seed_check
        from opt.opt_strategies import run_bandit
        from tests.optimization.test_walkforward_selection import fit_engine, two_candidates

        grid = two_candidates()
        cfg = OptConfig(optimizer="bandit", max_tickets_per_draw=1, quiet=True)
        train, held = [1, 2, 3], [4, 5]
        engine = fit_engine(cfg, grid[grid.dataset_index <= 3])
        primary = run_bandit(cfg, "primary", {}, grid, engine, held).diag_rows
        args = cfg, [123, 124, 125], grid, engine, train, held
        reference = opt_seed_check.replay_slice(*args, primary, cfg.seed)["bandit"]
        # With one ticket on this grid different arms have identical economics.
        self.assertEqual(len({s["net_eur"] for s in reference}), 1)
        self.assertIsNotNone(reference[0]["net_eur"])

        for reason, damaged in [("exposure", [dict(primary[0], tickets_count=0), primary[1]]),
                                ("evaluation draws", primary[:1]),
                                ("evaluation draws", [primary[0], primary[0]]),
                                ("profit", [dict(primary[0], profit=float("nan")), primary[1]])]:
            with self.subTest(reason=reason):
                samples = opt_seed_check.replay_slice(*args, damaged, cfg.seed)["bandit"]
                self.assertIsNone(samples[0]["net_eur"])
                self.assertIn(reason, samples[0]["reason"])
                self.assertEqual(samples[1:], reference[1:])

        def fail_middle(replica_cfg, *rest):
            if replica_cfg.seed == 124:
                raise RuntimeError("seed 124 failure")
            return run_bandit(replica_cfg, *rest)

        with patch.object(opt_seed_check, "run_bandit", side_effect=fail_middle):
            samples = opt_seed_check.replay_slice(*args, primary, cfg.seed)["bandit"]
        self.assertEqual(samples[0], reference[0])
        self.assertEqual(samples[2], reference[2])
        self.assertIsNone(samples[1]["net_eur"])
        self.assertIn("seed 124 failure", samples[1]["reason"])
        self.assertEqual(opt_seed_check.replay_slice(*args, primary, cfg.seed)["bandit"], reference)

    def test_evolutionary_replica_reuses_fit_and_searches_train_from_scratch(self):
        from opt import opt_seed_check, opt_strategies
        from tests.optimization.test_walkforward_selection import fit_engine, two_candidates

        cfg = OptConfig(optimizer="evo", seed=125, max_tickets_per_draw=2, max_overlap_k=7,
                        shortlist_m=2, beam=25, evo_pop_size=2, evo_generations=1, quiet=True)
        grid = two_candidates()
        train, held = [1, 2, 3], [4, 5, 6, 7]
        engine = fit_engine(cfg, grid[grid.dataset_index <= 3])
        first = opt_strategies.run_evolutionary(cfg, "primary", {}, grid, engine, held, train)
        args = cfg, [125, 126], grid, engine, train, held, first.diag_rows, 125
        with patch.object(opt_strategies, "_eval_params_over_eval",
                          wraps=opt_strategies._eval_params_over_eval) as fitness:
            samples = opt_seed_check.replay_slice(*args)["evolutionary"]
        self.assertEqual([s["net_eur"] for s in samples], [2099984, 3999984])
        self.assertGreater(len(fitness.call_args_list), 1)
        for call in fitness.call_args_list[:-1]:
            self.assertEqual(sorted(call.args[2].dataset_index.unique()), train)
            self.assertEqual(call.args[3], train)
        final = fitness.call_args_list[-1]
        self.assertIs(final.args[1], engine)
        self.assertEqual(final.args[3], held)
        self.assertNotEqual(final.args[4], first.summary["best_params"])
        self.assertEqual(opt_seed_check.replay_slice(*args)["evolutionary"], samples)

    def test_sensitivity_off_preserves_parent_execution_counts(self):
        from dynamix.entrypoints import orchestrator as orch
        from opt import opt_diagnostics, opt_strategies
        from tests.optimization.test_walkforward_selection import two_candidates

        for selection in ("all", "evo"):
            with self.subTest(selection=selection), tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
                cfg = OptConfig(validation="walk-forward", optimizer=selection, fold_train_size=3,
                                fold_eval_size=2, baseline_seeds=2, max_tickets_per_draw=1, beam=4,
                                evo_pop_size=2, evo_generations=1, quiet=True)
                write_statgrid_run_shards(two_candidates(), cfg.exports_dir / "fixture")
                default = selection == "all"
                counts = [(orch, "load_statgrid_run", 1), (orch, "_fit_engine_from_grid", 2),
                          (orch, "random_ticket_baseline", 2), (orch, "baseline_distribution", 2),
                          (opt_strategies, "random_ticket_baseline", 4),
                          (opt_diagnostics, "bootstrap_intervals", 6 if default else 2),
                          (orch, "run_greedy", 2 if default else 0), (orch, "run_milp", 2 if default else 0),
                          (orch, "run_bandit", 2 if default else 0), (orch, "run_evolutionary", 0 if default else 2)]
                with ExitStack() as stack:
                    spies = [(name, stack.enter_context(patch.object(module, name, wraps=getattr(module, name))), n)
                             for module, name, n in counts]
                    orch._run_optimize(cfg)
                    for name, spy, n in spies:
                        self.assertEqual(spy.call_count, n, name)

    def test_bandit_seed_witness_changes_arm_and_realized_net_at_equal_exposure(self):
        from opt.opt_strategies import run_bandit
        from tests.optimization.test_walkforward_selection import fit_engine, two_candidates

        cfg = OptConfig(max_tickets_per_draw=2, quiet=True, bandit_arms=[
            dict(name="tight", max_overlap_k=1, shortlist_m=2, beam=128, hit_threshold=3),
            dict(name="loose", max_overlap_k=6, shortlist_m=2, beam=128, hit_threshold=4),
        ])
        grid = two_candidates()
        engine = fit_engine(cfg, grid[grid.dataset_index <= 3])
        runs = [run_bandit(replace(cfg, seed=s), "fixture", {}, grid, engine, [4, 5, 6, 7]).diag_rows
                for s in (123, 124)]
        self.assertEqual([r[0]["arm"] for r in runs], ["tight", "loose"])
        self.assertEqual([[row["tickets_count"] for row in rows] for rows in runs], [[2] * 4] * 2)
        self.assertEqual([sum(row["profit"] for row in rows) for rows in runs], [2149984, 2049984])

        from opt import opt_seed_check
        cfg = replace(cfg, optimizer="all")
        args = cfg, [123, 124], grid, engine, [1, 2, 3], [4, 5, 6, 7], runs[0], 123
        with patch.object(opt_seed_check, "run_bandit", wraps=run_bandit) as bandit:
            replay = opt_seed_check.replay_slice(*args)
            self.assertEqual(bandit.call_count, 1)
            self.assertEqual(list(replay), ["bandit"])
            self.assertEqual([s["net_eur"] for s in replay["bandit"]], [2149984, 2049984])
        with patch.object(opt_seed_check, "run_bandit", side_effect=RuntimeError("injected")):
            failed = opt_seed_check.replay_slice(*args)["bandit"]
            self.assertEqual(failed[0], replay["bandit"][0])
            self.assertIsNone(failed[1]["net_eur"])
            self.assertIn("injected", failed[1]["reason"])
        self.assertEqual(opt_seed_check.replay_slice(*args), replay)
        self.assertEqual(opt_seed_check.replay_slice(*args, resumed=True), replay)
        different_seed = opt_seed_check.replay_slice(*args[:7], 122, resumed=True)["bandit"][0]
        self.assertIsNone(different_seed["net_eur"])
        self.assertIn("checkpoint strategy seed differs", different_seed["reason"])
        corrupted = [dict(r) for r in runs[0]]
        corrupted[0]["tickets"] = "stale cached selection"
        mismatch = opt_seed_check.replay_slice(*args[:6], corrupted, 123, resumed=True)["bandit"][0]
        self.assertIsNone(mismatch["net_eur"])
        self.assertIn("fresh strategy replay", mismatch["reason"])
