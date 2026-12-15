import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

from dynamix import insights_report as report, viz
from dynamix.coverage_map import grid_evidence, summary_evidence
from dynamix.rounding_comparison import ALL_ERAS, ERAS, comparison_frame


def fixture():
    rows = []
    for event, date, pred, truth, balls in (
        (2, "2022-03-24", 1.25, 1, (1, 1, 1, 2, 1, 1, 1)),
        (5, "2022-03-25", 4.5, 4, (4, 5, 4, 5, 4, 4, 5)),
        (8, "2022-03-26", 4.75, 5, (4, 5, 4, 5, 5, 5, 5)),
        (13, "2022-03-27", 60., 6, (60,) * 7),
    ):
        for ts in ("TS_1", "TS_6"):
            for rule, rounded in enumerate(balls, 1):
                rows.append((event, date, "model", ts, rule, pred, truth, rounded))
    frame = pd.DataFrame(rows, columns="dataset_index step_date model ts rounding_id pred true rounded".split())
    return frame.assign(hit=frame.true.eq(frame.rounded).astype(int), abs_err=(frame.true - frame.pred).abs())


def row(frame, rule):
    return next(r for r in frame.to_dict("records") if any(
        name.startswith(f"{rule} ") for name in r["Rules"].split(", ")))


class Roundings(unittest.TestCase):
    def test_paired_counts_groups_and_position_probabilities(self):
        data = grid_evidence(fixture())["rounding_comparison"]
        result = comparison_frame(data, "TS_1", ALL_ERAS, False)
        floor = row(result, 3)
        half = row(result, 2)
        self.assertEqual(floor["Rules"], "1 Truncate, 3 Floor")
        self.assertEqual(half["Rules"], "2 Half-up, 7 Half-away")
        self.assertEqual(row(result, 5)["Rules"], "5 Half-even, 6 Half-down")
        self.assertEqual(floor["Hits"], half["Hits"])
        self.assertEqual([floor[k] for k in ("Eligible", "Hits", "Different balls", "Rule alone hit",
                                              "Half-up alone hit")], [4, 2, 2, 1, 1])
        p4 = math.comb(46, 4) / math.comb(50, 5)
        p5 = math.comb(45, 4) / math.comb(50, 5)
        self.assertAlmostEqual(floor["Expected hits"], .1 + 2*p4)
        self.assertAlmostEqual(floor["Expected rate"], (.1 + 2*p4)/4)
        self.assertAlmostEqual(floor["Hit count SD"], math.sqrt(.09 + 2*p4*(1-p4)))
        self.assertAlmostEqual(floor["Expected rule alone"], 2*p4)
        self.assertAlmostEqual(floor["Expected half-up alone"], 2*p5)
        pooled = row(comparison_frame(data, viz.ALL_POSITIONS, ALL_ERAS, True), 3)
        self.assertEqual(pooled["Eligible"], 8)
        self.assertAlmostEqual(pooled["Expected hits"], .1 + 2*p4 + .2 + 2*8/66)
        self.assertTrue(pd.isna(pooled["Hit count SD"]))
        no_tie = fixture().query("dataset_index != 5")
        groups = comparison_frame(grid_evidence(no_tie)["rounding_comparison"], "TS_1", ALL_ERAS, False)
        self.assertEqual(row(groups, 2)["Rules"], "2 Half-up, 5 Half-even, 6 Half-down, 7 Half-away")

    def test_ball_zero_contributes_no_chance(self):
        grid = fixture().query("ts == 'TS_1' and dataset_index in [2, 5]").copy()
        grid["ts"] = "TS_5"
        low = grid.dataset_index == 2
        grid.loc[low, "pred"] = 0.4
        grid.loc[low, "true"] = 5
        grid.loc[low, "rounded"] = grid.loc[low, "rounding_id"].eq(4).astype(int)
        grid.loc[~low, ["pred", "true", "rounded"]] = 50
        grid["hit"] = grid.rounded.eq(grid.true).astype(int)
        grid["abs_err"] = (grid.true - grid.pred).abs()
        data = grid_evidence(grid)["rounding_comparison"]
        half = row(comparison_frame(data, "TS_5", ALL_ERAS, False), 2)
        self.assertEqual((half["Eligible"], half["Omitted"], half["Hits"]), (2, 0, 1))
        # A rounded 0 has no chance. The maximum is 50 whenever the draw contains it.
        self.assertAlmostEqual(half["Expected hits"], 5 / 50)

    def test_ambiguous_rounding_cells_are_omitted(self):
        grid = fixture()
        altered_rule = grid.query("dataset_index == 2 and ts == 'TS_1' and rounding_id == 3")
        forecasts = grid.copy()
        forecasts.loc[altered_rule.index, "pred"] = 1.4
        fractional = grid.astype({"rounded": float})
        fractional.loc[altered_rule.index, "rounded"] = 1.5
        for label, damaged in (
            ("conflicting balls for the same rule", pd.concat([grid, altered_rule.assign(rounded=2)])),
            ("different raw forecasts", forecasts),
            ("fractional rounded ball", fractional),
        ):
            with self.subTest(label=label):
                data = grid_evidence(damaged)["rounding_comparison"]
                half = row(comparison_frame(data, "TS_1", ALL_ERAS, False), 2)
                self.assertEqual((half["Eligible"], half["Omitted"], half["Hits"]), (3, 1, 1))

    def test_missing_dates_conflicts_duplicate_and_incomplete_rows(self):
        grid = fixture()
        original = grid_evidence(grid)
        self.assertEqual(grid_evidence(pd.concat([grid, grid]))["rounding_comparison"],
                         original["rounding_comparison"])
        # A partial cell still proves a near miss but cannot compare all seven rules.
        partial = grid.drop(grid.query("dataset_index == 5 and ts == 'TS_1' and rounding_id == 7").index)
        partial.loc[(partial.dataset_index == 8) & (partial.ts == "TS_1") & (partial.rounding_id == 3), "true"] = 4
        partial.loc[(partial.dataset_index == 13) & (partial.ts == "TS_1"), "pred"] = float("inf")
        partial.loc[partial.dataset_index == 2, "step_date"] = "N/A"
        partial.loc[partial.index[-1], "step_date"] = "2024-01-01"
        summary = grid_evidence(partial)
        self.assertEqual(summary["backtest_coverage"]["codes"][1][0], "1")
        data = summary["rounding_comparison"]
        main = row(comparison_frame(data, "TS_1", ALL_ERAS, False), 2)
        self.assertEqual((main["Eligible"], main["Omitted"], main["Hits"]), (1, 3, 1))
        self.assertAlmostEqual(main["Expected hits"], .1)
        star = row(comparison_frame(data, "TS_6", ERAS[2], True), 2)
        self.assertEqual(star["Eligible"], 2)
        self.assertTrue(pd.isna(star["Expected hits"]))
        unverified = row(comparison_frame(original["rounding_comparison"], "TS_6", ERAS[0], False), 2)
        self.assertTrue(pd.isna(unverified["Expected hits"]))
        self.assertEqual(unverified["Hits"], 1)
        self.assertTrue(pd.isna(row(comparison_frame(data, "TS_1", ERAS[1], True), 2)["Hit rate"]))
        folded = summary_evidence(grid, {}, {"train_steps_dataset_index": [2], "eval_steps_dataset_index": [5]},
                                  rolling=True)
        self.assertEqual(row(comparison_frame(folded["rounding_comparison"], "TS_6", ALL_ERAS, True), 2)["Eligible"], 2)
        for summary in ({}, {"rounding_comparison":data,"coverage_unavailable":"State mismatch"},
                        summary_evidence(grid, {"permutation_arm": "shuffle"}, {})):
            self.assertIsInstance(viz.comparing_roundings({"summary": summary})[0], viz.Unavailable)

    def test_saved_grid_and_summary_cli_confirm_date_and_preserve_sources(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reports = root / "Output/Reports"
        directory = reports / "Exports/StatGrid/synthetic-roundings"
        directory.mkdir(parents=True)
        shard = directory / "grid_part_0001.csv"
        fixture().to_csv(shard, index=False)
        original = shard.read_bytes()
        run = report.read_grid(reports, directory.name)
        summary = root / "synthetic-summary.json"
        summary.write_text(json.dumps(dict(run.summary, opt_run_id="synthetic", scoreboard={})), encoding="utf-8")
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))),
                   DYNAMIX_OUTPUT_DIR=str(reports.parent))
        paths = []
        for source in (["--grid", directory.name], [str(summary)]):
            command = [sys.executable, "-m", "dynamix.insights_report", *source, "--position", "TS_6",
                       "--era", ERAS[0], "--verified-star-dates"]
            result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            target = Path(result.stdout.strip().splitlines()[-1])
            self.assertIn("verified-stars", target.name)
            html = target.read_text(encoding="utf-8")
            self.assertIn("Comparing the roundings", html)
            self.assertIn("<td>0.2</td>", html)
            paths.append(target)
        self.assertNotEqual(*paths)
        self.assertEqual(shard.read_bytes(), original)
