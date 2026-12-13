import itertools
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace

import pandas as pd

from opt.opt_config import OptConfig
from opt.opt_data import compute_grid_fingerprint
from opt.opt_permutation import experiment, measurement, permutation_mapping, reassign, run_permutation, summarize, truth_vectors
from opt.opt_state import validate_resume_or_fail


def synthetic_grid(flat=False):
    """Only one EVAL candidate per position. TRAIN has both hit classes after any assignment."""
    rows = []
    for n in range(1, 7):
        for p, ts in enumerate(OptConfig().ts_list):
            offset = p if p < 5 else p - 5
            value = (1 if flat else n) + offset
            models = [("useful", value), ("duplicate", value)]
            if n <= 3:
                models.extend((f"fixed{i}", i + offset) for i in range(1, 7))
            for model, rounded in models:
                for rid in (1, 2):
                    pred = rounded + .25
                    rows.append(dict(dataset_index=n * 10, ts=ts, model=model, rounding_id=rid,
                                     pred=pred, rounded=rounded, true=value, hit=int(rounded == value),
                                     abs_err=abs(pred - value)))
    return pd.DataFrame(rows)


class PermutationContracts(unittest.TestCase):
    def setUp(self):
        self.cfg = OptConfig()
        self.grid = synthetic_grid()
        self.split = dict(train_steps_dataset_index=[10, 20], eval_steps_dataset_index=[40, 50, 60])

    def test_complete_vectors_move_under_stationary_candidates(self):
        grid = self.grid
        vectors = truth_vectors(grid, self.cfg.ts_list)
        mapping = {10:20, 20:10, 40:60, 50:40, 60:50}
        h = reassign(grid, vectors, mapping)
        pd.testing.assert_frame_equal(grid.drop(columns=["true","hit","abs_err"]),
                                      h.drop(columns=["true","hit","abs_err"]))
        for dst, group in h.groupby("dataset_index"):
            expected = vectors.loc[mapping.get(dst, dst)]
            self.assertEqual(group.true.tolist(), group.ts.map(expected).tolist())
            self.assertEqual(group.hit.tolist(), (group.rounded == group.true).astype(int).tolist())
            self.assertEqual(group.abs_err.tolist(), abs(group.pred-group.true).tolist())
        self.assertEqual((h.true.iloc[0],h.hit.iloc[0],h.abs_err.iloc[0]), (2,0,.75))
        pd.testing.assert_frame_equal(grid[grid.dataset_index==30], h[h.dataset_index==30])
        for bad in (grid.drop(grid[(grid.dataset_index==10)&(grid.ts=="TS_1")].index),
                    pd.concat([grid, grid.iloc[[0]].assign(true=3)])):
            with self.assertRaisesRegex(ValueError, "consistent truth"):
                truth_vectors(bad, self.cfg.ts_list)

    def test_seed_schedule_and_partition_membership(self):
        seed, mapping = permutation_mapping(self.split, 410, 1)
        self.assertEqual((seed,mapping), permutation_mapping(self.split, 410, 1))
        self.assertNotEqual(mapping, permutation_mapping(self.split, 411, 1)[1])
        for ids in self.split.values():
            self.assertEqual(sorted(mapping[i] for i in ids), ids)
        single = dict(train_steps_dataset_index=[10],eval_steps_dataset_index=[20])
        self.assertEqual(permutation_mapping(single,0,1)[1],{10:10,20:20})

    def test_scoring_reveals_truth_after_candidate_and_ticket_selection(self):
        from opt.opt_engine import ConditionalProbEngine
        from opt.opt_features import build_truth_history_tables
        from opt.opt_strategies import run_greedy
        from tests.optimization.test_walkforward_selection import two_candidates

        grid = two_candidates()
        train = [1,2,3]
        cfg = replace(self.cfg, quiet=True, max_tickets_per_draw=1)
        history = build_truth_history_tables(grid, cfg.ts_list, train)
        engine = ConditionalProbEngine(cfg, history)
        engine.fit_on_train(grid,train)
        shuffled = reassign(grid,truth_vectors(grid,cfg.ts_list),{4:5,5:4})
        first, second = [run_greedy(cfg,"synthetic-frozen",{},g,engine,[4]).diag_rows[0]
                         for g in (grid,shuffled)]
        for field in ("tickets","q_per_ticket","q_any"):
            self.assertEqual(first[field],second[field])
        self.assertNotEqual(first["realized_max_hits"],second["realized_max_hits"])

    def test_exhaustive_alignment_and_flat_scores(self):
        for flat in (False, True):
            g = synthetic_grid(flat)
            vectors = truth_vectors(g,self.cfg.ts_list)
            totals = []
            for order in itertools.permutations([40,50,60]):
                h = reassign(g,vectors,dict(zip([40,50,60],order)))
                tickets = h[(h.dataset_index>=40)&(h.model=="useful")&(h.rounding_id==1)]
                totals.append(sum(tickets.groupby("dataset_index").hit.sum()==7))
            self.assertEqual(totals, [3]*6 if flat else [3,1,1,0,0,1])

    def test_tail_ties_failure_and_zero(self):
        def valid(edge):
            return dict(status="valid", edge_eur=edge, reason=None)
        trial = [valid(i) for i in (-5,0,10,20)]
        row = summarize(valid(10),trial)
        self.assertEqual((row["tail_count"], row["tie_count"], row["permutation_p"]), (2,1,.6))
        self.assertEqual(summarize(valid(0),[valid(0)]*9)["permutation_p"],1)
        self.assertEqual(summarize(valid(1),[valid(0)]*9)["permutation_p"],.1)
        trial.append(dict(status="failed",edge_eur=None,reason="fit"))
        row = summarize(valid(10),trial)
        self.assertEqual((row["planned"],row["failed"],row["valid"],row["permutation_p"]),(5,1,4,None))

    def test_measurement_requires_complete_economic_observations(self):
        row = dict(edge_eur=0., sample_status="valid", evaluated_draws=3, actual_tickets=3,
                   exposure="matched", verdict="UNCERTAIN")
        for changes in ({}, {"edge_eur":float("inf")},{"actual_tickets":2},{"evaluated_draws":2},
                        {"sample_status":"invalid"},{"exposure":"mismatched"}):
            summary = dict(scoreboard={"greedy":dict(row, **changes)},results={})
            r = measurement(summary,"greedy",[40,50,60],1)
            self.assertEqual(r["status"], "unavailable" if changes else "valid")
        summary = dict(scoreboard={"milp":row},results={"milp":{"note":"fell back to greedy"}})
        self.assertEqual(measurement(summary,"milp",[40,50,60],1)["reason"],"MILP backend unavailable")
        self.assertEqual(measurement(summary,"bandit",[40,50,60],1)["reason"],"strategy row absent")

    def test_full_identity_and_state_domain(self):
        g = pd.concat([self.grid[self.grid.dataset_index==10].assign(dataset_index=i) for i in range(60)])
        fp = compute_grid_fingerprint(g,self.cfg.ts_list)
        key = experiment(self.cfg,"syn",g,self.split)["identity"]
        other_split = dict(self.split, train_steps_dataset_index=[10, 20, 30])
        self.assertNotEqual(experiment(self.cfg,"syn",g,other_split)["identity"],key)
        with patch("opt.opt_permutation.source_manifest", return_value={"opt/new.py": "changed"}):
            self.assertNotEqual(experiment(self.cfg,"syn",g,self.split)["identity"],key)
        for col in ("true","pred"):
            h = g.copy()
            h.loc[h.dataset_index==30,col]+=1
            self.assertEqual(compute_grid_fingerprint(h,self.cfg.ts_list), fp)
            self.assertNotEqual(experiment(self.cfg,"syn",h,self.split)["identity"],key)
        self.assertNotEqual(experiment(replace(self.cfg,beam=42),"syn",g,self.split)["identity"],key)
        arm_fp = dict(fp,permutation_arm="control")
        for source,target in ((fp,arm_fp),(arm_fp,fp)):
            with self.assertRaisesRegex(RuntimeError,"permutation arm"):
                validate_resume_or_fail(dict(grid_run_id="syn",grid_fingerprint=source),grid_run_id="syn",
                                        grid_fingerprint=target,config_identity={},slice_info={})
        for resume in ("latest","some/real/state.pkl.gz"):
            with self.assertRaisesRegex(ValueError,"fresh isolated state"):
                replace(self.cfg,control="permutation",control_seed=1,resume=resume)

    def test_optimizer_receives_observed_grid_and_each_recorded_assignment(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = replace(self.cfg, opt_dir=root, optimizer="greedy", control="permutation", control_seed=410)
        received = []
        identities = []

        def capture(local, run_id, arm, membership, start, grid_fp):
            received.append(arm.copy())
            identities.append(grid_fp.get("permutation_arm"))
            (local.opt_dir/"summary_current.json").write_text('{"scoreboard": {}, "results": {}}')

        path = run_permutation(cfg, "synthetic-capture", self.grid, self.split, capture)
        science = json.loads(path.read_text())["scientific"]
        self.assertEqual(len(received), 10)
        self.assertEqual(science["replicates"], 9)
        pd.testing.assert_frame_equal(received[0], self.grid)
        self.assertNotIn(None, identities)
        self.assertEqual(len(set(identities)), 10)
        assignments = science["assignments"]
        self.assertEqual([a["replicate"] for a in assignments], list(range(1, 10)))
        self.assertEqual(len({a["seed_hex"] for a in assignments}), 9)
        self.assertGreater(len({tuple(a["source_by_destination"].values()) for a in assignments}), 1)
        vectors = self.grid.groupby(["dataset_index", "ts"]).true.first().to_dict()
        for arm, assignment in zip(received[1:], assignments):
            mapping = assignment["source_by_destination"]
            expected = [vectors[mapping.get(str(row.dataset_index), row.dataset_index), row.ts]
                        for row in self.grid.itertuples()]
            self.assertEqual(arm.true.tolist(), expected)
            self.assertEqual(arm.hit.tolist(), (self.grid.rounded == expected).astype(int).tolist())
            self.assertEqual(arm.abs_err.tolist(), abs(self.grid.pred - expected).tolist())

    def test_control_scope_and_membership_guards(self):
        from dynamix.entrypoints.orchestrator import _run_optimize
        for orphan in (dict(control_seed=1), dict(control_replicates=2)):
            with self.assertRaisesRegex(ValueError, "require --control permutation"):
                replace(self.cfg, **orphan)
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = replace(self.cfg, opt_dir=root, grid_run_id="synthetic", control="permutation", control_seed=1)
        overlap = dict(self.split, eval_steps_dataset_index=[20, 40])
        with self.assertRaisesRegex(ValueError, "TRAIN strictly before EVAL"):
            run_permutation(cfg, "synthetic", self.grid, overlap, None)
        with patch("dynamix.entrypoints.orchestrator.load_statgrid_run", return_value=self.grid):
            with self.assertRaisesRegex(ValueError, "requires single-split"):
                _run_optimize(replace(cfg, validation="walk-forward", fold_train_size=2, fold_eval_size=2))
        self.assertEqual(list(root.iterdir()), [])

    def test_partial_run_keeps_attempts_and_failure_diagnostics_isolated(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = replace(self.cfg, opt_dir=root, optimizer="greedy", max_tickets_per_draw=1,
                      control="permutation", control_seed=123, control_replicates=3)
        locations = []

        def partial(local, run_id, arm, membership, start, grid_fp):
            locations.append(local.opt_dir)
            self.assertTrue(all(path.is_relative_to(local.opt_dir) for path in
                                (local.state_dir, local.diag_dir, local.diag_history_dir, local.graphs_dir)))
            if local.opt_dir.name == "shuffle_2":
                raise ValueError("synthetic fitting failure")
            row = dict(sample_status="valid", exposure="matched", evaluated_draws=3,
                       actual_tickets=3, edge_eur=0)
            board = {} if local.opt_dir.name == "shuffle_3" else {"greedy":row}
            (local.opt_dir/"summary_current.json").write_text(json.dumps(dict(scoreboard=board, results={})))

        first = run_permutation(cfg,"synthetic-failure",self.grid,self.split,partial)
        second = run_permutation(cfg,"synthetic-failure",self.grid,self.split,partial)
        self.assertNotEqual(first,second)
        self.assertEqual(len(set(locations)),8)
        science = json.loads(first.read_text())["scientific"]
        self.assertEqual(science,json.loads(second.read_text())["scientific"])
        row = science["scoreboard"]["greedy"]
        self.assertEqual((row["planned"],row["valid"],row["failed"],row["unavailable"],row["permutation_p"]),
                         (3,1,1,1,None))
        self.assertIn("synthetic fitting failure",(locations[2]/"failure.txt").read_text())
        self.assertFalse((root/"summary_current.json").exists())
