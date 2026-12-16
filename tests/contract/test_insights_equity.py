import copy
import unittest
from unittest.mock import patch

import pandas as pd

from dynamix import insights_report as report, viz
from opt.opt_config import OptConfig
from opt.opt_diagnostics import equity_evidence
from opt.opt_strategies import baseline_distribution


EVENTS = [4, 9, 15, 23]


def fixture():
    rows = []
    scoreboard = {}
    for model, profit, tickets in (("spike", [0, 0, 0, 40], 2), ("steady", [10] * 4, 2),
                                   ("underfilled", [0, 0, 0, 0], 1)):
        rows.extend({"optimizer": model, "dataset_index": event, "profit": net, "tickets_count": tickets}
                    for event, net in zip(EVENTS, profit))
        scoreboard[model] = dict(sample_status="valid", net_eur=sum(profit), actual_tickets=4 * tickets,
                                 control_tickets_per_draw=2, exposure="matched" if tickets == 2 else "mismatched")
    scoreboard["steady"]["analytic_comparison"] = "higher"
    scoreboard["analytic_reference"] = dict(status="measured", exposure="matched", net_eur=20,
                                           eval_draw_ids=EVENTS,
                                           draws=[dict(dataset_index=i, net_eur=5) for i in EVENTS])
    diagnostics = pd.DataFrame(rows[::-1])
    band = dict(events=EVENTS, first_seed=0, seeds=2, tickets_per_draw=2,
                p5=[-9, 0, -9, 0], p95=[9, 0, 9, 0])
    equity = equity_evidence(diagnostics, scoreboard, EVENTS, 2., band)
    return dict(opt_run_id="synthetic-equity", scoreboard=scoreboard, slice={"eval_steps_dataset_index": EVENTS},
                baseline_distribution=dict(n_seeds=2, p5=0, p95=0), equity=equity), diagnostics


class Equity(unittest.TestCase):
    def test_seed_paths_before_quantiles_and_one_point_limits(self):
        for paths, events, expected in (([[10, -10], [-10, 10]], [9, 4], ([-9, 0], [9, 0])),
                                        ([[10, -10]], [9, 4], ([10, 0], [10, 0])),
                                        ([[10]], [9], ([10], [10]))):
            with self.subTest(paths=paths):
                samples = [
                    dict(net_eur=sum(values), n_tickets=2,
                         observations=[dict(dataset_index=i, profit=p) for i, p in zip(events, values)])
                    for values in paths
                ]
                cfg = OptConfig(baseline_seeds=len(paths), max_tickets_per_draw=2)
                truth = dict.fromkeys(events, ())
                with patch("opt.opt_strategies.random_ticket_baseline", side_effect=samples) as seeded:
                    distribution = baseline_distribution(cfg, {}, eval_truth=truth, include_equity=True)
                self.assertEqual([call.kwargs["seed"] for call in seeded.call_args_list], list(range(len(paths))))
                band = distribution.pop("equity_band")
                self.assertEqual(band["events"], events)
                self.assertEqual((band["p5"], band["p95"]), expected)
                with patch("opt.opt_strategies.random_ticket_baseline", side_effect=samples):
                    self.assertEqual(distribution, baseline_distribution(cfg, {}, eval_truth=truth))
                broken = copy.deepcopy(samples)
                broken[0]["observations"][0]["dataset_index"] = 103
                with patch("opt.opt_strategies.random_ticket_baseline", side_effect=broken):
                    rejected = baseline_distribution(cfg, {}, eval_truth=truth, include_equity=True)
                self.assertEqual(rejected.pop("equity_band"), {})
                self.assertEqual(rejected, distribution)

    def test_equity_shape_cost_matched_random_and_rule_only(self):
        summary, _ = fixture()
        run = report.SavedRun("fixture", "a" * 64, summary, 0)
        panels = {s.title.rsplit(" · ", 1)[-1]: s for s in viz.equity_curves({"summary": summary})}
        self.assertEqual(set(panels), {"spike", "steady", "underfilled"})
        spike, steady, underfilled = [panels[k] for k in ("spike", "steady", "underfilled")]
        self.assertEqual(list(spike.figure.data[2].x), EVENTS)
        self.assertEqual(list(spike.figure.data[2].y), [0, 0, 0, 40])
        self.assertEqual(list(steady.figure.data[2].y), [10, 20, 30, 40])
        self.assertEqual(list(steady.figure.data[3].y), [5, 10, 15, 20])
        self.assertEqual(spike.figure.layout.shapes[0].y0, 0)
        self.assertEqual(spike.frame["Cumulative ticket cost EUR"].tolist(), [4, 8, 12, 16])
        self.assertEqual(list(spike.figure.data[0].y), spike.frame["Random p5 EUR"].tolist())
        self.assertEqual(spike.frame["Random seeds"].tolist(), [2] * 4)
        self.assertIn("across 2 seeds", spike.evidence)
        self.assertEqual(list(underfilled.figure.data[0].y), [0] * 4)
        self.assertIn("exposure differs", underfilled.evidence)
        self.assertNotIn("Random p5 EUR", underfilled.frame)
        html = report.render_html(run, list(panels.values()))
        self.assertIn("Cumulative ticket cost EUR", html)
        self.assertIn(viz.EQUITY_GUIDE, html)

    def test_reject_incomplete_and_mismatched_evidence(self):
        summary, rows = fixture()
        band = summary["equity"]["band"]
        missing = rows.iloc[1:]
        summary["equity"] = equity_evidence(missing, summary["scoreboard"], EVENTS, 2, band)
        panels = viz.equity_curves({"summary": summary})
        self.assertIsInstance(panels[-1], viz.Unavailable)
        self.assertIsInstance(panels[0], viz.Section)
        for damaged in (pd.concat([rows, rows.iloc[:1]]),
                        rows.assign(profit=rows.profit.where(rows.dataset_index != 4, float("nan")))):
            evidence = equity_evidence(damaged, summary["scoreboard"], EVENTS, 2, band)
            self.assertIn("reason", evidence["strategies"]["underfilled"])

        for old in ({"baseline_distribution": {"net_eur_by_seed": [0, 0]}},
                    dict(summary, coverage_unavailable="Saved optimizer state has no matching full grid."),
                    dict(summary, grid_fingerprint={"permutation_arm": "arm"}),
                    dict(summary, slice={"eval_steps_dataset_index": EVENTS[::-1]})):
            self.assertIsInstance(viz.equity_curves({"summary": old})[0], viz.Unavailable)
        summary, _ = fixture()
        summary["equity"]["band"]["events"] = EVENTS[::-1]
        self.assertNotIn("Random seeds", viz.equity_curves({"summary": summary})[0].frame)

    def test_strategy_row_count_and_profit_sum(self):
        summary, rows = fixture()
        band = summary["equity"]["band"]
        scoreboard = summary["scoreboard"]
        # A zero-cost, zero-profit duplicate preserves aggregate totals and the set of IDs.
        duplicate = rows.iloc[:1].assign(tickets_count=0, profit=0)
        repeated = equity_evidence(pd.concat([rows, duplicate]), scoreboard, EVENTS, 2, band)
        self.assertIn("reason", repeated["strategies"]["underfilled"])
        wrong_profit = rows.copy()
        wrong_profit.loc[wrong_profit.optimizer == "underfilled", "profit"] = 1
        inconsistent = equity_evidence(wrong_profit, scoreboard, EVENTS, 2, band)
        self.assertIn("reason", inconsistent["strategies"]["underfilled"])

    def test_band_matches_distribution_and_has_ordered_bounds(self):
        for field, altered in (("p5", [-9, 0, -9, -1]),
                               ("seeds", 3),
                               ("p95", [-10, 0, 9, 0])):
            with self.subTest(field=field):
                summary, _ = fixture()
                summary["equity"]["band"][field] = altered
                spike = viz.equity_curves({"summary": summary})[0]
                self.assertIsInstance(spike, viz.Section)
                self.assertNotIn("Random seeds", spike.frame)
                self.assertEqual([trace.name for trace in spike.figure.data], ["spike"])

    def test_fold_scope_rule_reference_membership_and_single_seed_note(self):
        summary, _ = fixture()
        summary["cross_fold_status"] = "fold_component"
        summary["scoreboard"]["analytic_reference"]["eval_draw_ids"] = [4, 9, 15, 24]
        # The reference's observation IDs remain equal, so a separate metadata check matters.
        steady = viz.equity_curves({"summary": summary})[1]
        self.assertIn("Fold EVAL only.", steady.evidence)
        self.assertNotIn("Rule-only cumulative net EUR", steady.frame)
        self.assertEqual([trace.name for trace in steady.figure.data], ["Random p5", "Random p95", "steady"])
        summary["equity"]["band"].update(seeds=1, p5=[0] * 4, p95=[0] * 4)
        summary["baseline_distribution"]["n_seeds"] = 1
        spike = viz.equity_curves({"summary": summary})[0]
        self.assertEqual(spike.frame["Random seeds"].tolist(), [1] * 4)
        self.assertIn("single seed's path", spike.evidence)
        self.assertNotIn("32 seeds", spike.evidence)
