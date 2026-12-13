import csv
import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from opt.opt_config import OptConfig
from tests._builders import write_statgrid_run_shards
from tests._util import chdir


def three_hit_grid(folds=2, concentrated_pool=False):
    """One ticket per draw, three matches except for one two-match draw per fold."""
    rows = []
    series = OptConfig().ts_list
    for draw in range(40 * (1 + folds)):
        # Alternate ranges in the four miss positions to isolate the strategy’s
        # three-position signal. The concentrated variant repeats the third block.
        block = draw // 40
        phase = block % 2
        offset = draw
        if concentrated_pool and block >= 2:
            phase = 0
            offset = 0
        for position, ts in enumerate(series):
            if position < 3:
                value = 2 + 8 * position + offset % 6
            elif position < 5:
                value = 2 + 8 * position + 3 * phase + offset % 3
            else:
                value = 1 + 6 * (position - 5) + 2 * phase + offset % 2
            hit = position < 3 and not (draw % 40 == 39 and position == 2)
            truth = value if hit else value + 1
            prediction = value if position < 3 else value + 0.4
            rows.append(dict(dataset_index=draw + 1, ts=ts, model="synthetic", rounding_id=1,
                             pred=float(prediction), rounded=value, true=truth,
                             abs_err=abs(prediction - truth), hit=int(hit)))
    return pd.DataFrame(rows)


def run_three_hit_grid(folds=2, concentrated_pool=False, **settings):
    """Caller owns the temporary working directory."""
    from dynamix.entrypoints.orchestrator import _run_optimize
    from dynamix.webapp.optimize_results import latest_walkforward

    cfg = OptConfig(validation="walk-forward", optimizer="greedy", fold_train_size=40,
                    fold_eval_size=40, baseline_seeds=2, max_tickets_per_draw=1, beam=4, quiet=True, **settings)
    write_statgrid_run_shards(three_hit_grid(folds, concentrated_pool), cfg.exports_dir / "fixture")
    _run_optimize(cfg)
    return latest_walkforward(cfg.opt_dir)


class HistoricalEvidence(unittest.TestCase):
    def test_independent_recommendation_gates_from_real_fold_economics(self):
        from math import sqrt

        for failing, concentrated, settings in [(None, False, {}), ("ci_majority", False, {"max_edge_width_per_draw": .99}),
                                                ("calibration", False, {"max_edge_ece": .02}), ("stability", True, {})]:
            with self.subTest(failing=failing), tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
                report = json.loads(run_three_hit_grid(3, concentrated, **settings).read_text())
                candidate, = report["strategy_evaluation"]["candidates"]
                rows = report["rows"]
                self.assertEqual(len(rows), 3)
                self.assertTrue(all(r["included"] and r["calibration_available"] for r in rows))
                means = [r["edge_eur"] / (r["planned_draws"] + abs(r["edge_eur"])) for r in rows]
                avg, ece = sum(means)/3, sum(r["qany_ece"] for r in rows)/3
                score = avg - .5 * sqrt(sum((v-avg)**2 for v in means)/3) - ece
                votes = sum(r["edge_eur_ci_low"] > 0 and
                            0 < r["edge_eur_ci_high"]-r["edge_eur_ci_low"] <= 40*settings.get("max_edge_width_per_draw", 1.)
                            for r in rows)
                expected = dict(stability=score > 0, calibration=ece <= settings.get("max_edge_ece", .1),
                                ci_majority=votes >= 2)
                self.assertAlmostEqual(candidate["score"], score)
                self.assertEqual(candidate["positive_votes"], votes)
                self.assertEqual({name: gate["passed"] for name, gate in candidate["gates"].items()}, expected)
                self.assertEqual([name for name, passed in expected.items() if not passed], [failing] if failing else [])
                self.assertEqual(report["strategy_evaluation"]["recommended_strategies"], [] if failing else ["greedy"])

    def test_strategy_calibration_survives_summary_readback(self):
        from opt.opt_diagnostics import ensure_dirs, write_final_summary
        from opt.opt_walkforward import _read_fold

        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            cfg = OptConfig(validation="walk-forward", fold_eval_size=10, fold_train_size=2)
            ensure_dirs(cfg)
            held = list(range(3, 13))
            membership = dict(fold=1, train_steps_dataset_index=[1, 2], eval_steps_dataset_index=held)
            base = dict(net_eur=-20., n_tickets=1, draws=10, best_hits_per_draw=[0] * 10)
            data = [dict(optimizer=s, dataset_index=d, tickets_count=1, q_any=.5,
                         hit_threshold=3 + (d % 2), success_ge_H=outcome, profit=profit)
                    for d in held for s, outcome, profit in (("greedy", 1, 48.), ("bandit", 0, -2.))]
            for missing in (False, True):
                if missing:
                    data[1]["q_any"] = None
                write_final_summary(cfg, "fixture", "fixture", {}, membership, {}, pd.DataFrame(data),
                                    pd.DataFrame(), baseline=base)
                path = cfg.opt_dir / "summary_current.json"
                raw = json.loads(path.read_text())
                _, rows = _read_fold(cfg.opt_dir, membership, {}, path, ["greedy", "bandit"])
                self.assertEqual(rows[0]["qany_ece"], .5)
                self.assertEqual(rows[1]["calibration_available"], not missing)
                if missing:
                    self.assertIsNone(rows[1]["qany_ece"])
                else:
                    self.assertEqual(raw["diagnostics"]["calibration_metrics"]["overall"]["ece"], 0.)
                    self.assertEqual(rows[1]["qany_ece"], .5)

    def test_attainable_positive_intervals_at_default_economics(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(Path(tmp)):
            path = run_three_hit_grid()
            report = json.loads(path.read_text())
            with path.with_suffix(".csv").open(newline="") as stream:
                csv_rows = list(csv.DictReader(stream))
            self.assertEqual(len(report["rows"]), 2)
            for fold, row, csv_row in zip(report["folds"], report["rows"], csv_rows, strict=True):
                summary = path.parent / fold["summary_path"]
                draws = pd.read_csv(summary.parent / "Diagnostics/diagnostics_current.csv")
                self.assertEqual(draws.success_ge_H.sum(), 39)
                self.assertEqual(draws.profit.sum(), 39 * 8 - 2)
                self.assertEqual(draws.tickets_count.tolist(), [1] * 40)
                self.assertEqual(row["edge_eur"], draws.profit.sum() - fold["control"]["net_eur"])
                self.assertEqual([row[k] for k in ("edge_eur", "edge_eur_ci_low", "edge_eur_ci_high")],
                                 [390, 360, 400])
                self.assertEqual(float(csv_row["edge_eur"]), row["edge_eur"])
                self.assertTrue(row["calibration_available"])
                self.assertAlmostEqual(row["qany_ece"], abs(draws.q_any.mean() - 39 / 40))
                self.assertEqual(row["verdict"], "ROBUST_EDGE")
