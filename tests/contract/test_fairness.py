import copy
import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from dynamix.demo import generate
from dynamix.fairness import analyze, matches_report


class Fairness(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "seed14001.csv"
        generate(self.path, 200, 14001, ball=1, weight=10)

    def test_strong_main_plant_and_report_identity(self):
        report = analyze(self.path.read_bytes(), self.path.name)
        rows = report["tests"]
        self.assertEqual(len(rows), 81)
        balls = {(r["pool"], r["target"]): r for r in rows if r["kind"] == "ball"}
        main = balls["main", 1]
        self.assertEqual((main["observed"], main["expected"]), (200, 20))
        self.assertAlmostEqual(main["p_raw"] / 1e-200, 1)
        self.assertAlmostEqual(main["p_adjusted"] / 8.1e-199, 1)
        self.assertIn("main ball 1 (all)", report["conclusion"])
        self.assertEqual(main["conclusion"], "Deviation detected")
        self.assertNotEqual(balls["star", 1]["observed"], 200)
        self.assertTrue(all(r["p_raw"] is r["p_adjusted"] is None for r in rows if r["pool"] == "star"))
        ordered = sorted((r for r in rows if r["p_raw"] is not None), key=lambda row: row["p_raw"])
        oracle = np.maximum.accumulate([min(1., (81-i)*row["p_raw"]) for i, row in enumerate(ordered)])
        np.testing.assert_array_equal(oracle, [r["p_adjusted"] for r in ordered])
        self.assertEqual(report["resolution"], .0001)
        self.assertTrue(matches_report(copy.deepcopy(report), report))
        bad = copy.deepcopy(report)
        bad["tests"][0]["observed"] = []
        self.assertFalse(matches_report(bad, report))
        shuffled = pd.read_csv(self.path).iloc[::-1].to_csv(index=False).encode()
        other = analyze(shuffled, self.path.name)
        self.assertEqual(rows, other["tests"])
        self.assertFalse(matches_report(other, report))

    def test_exact_fair_star_marginals_and_forced_star(self):
        pairs = [pair for size in (10, 12) for pair in itertools.combinations(range(1, size+1), 2)]
        frame = pd.read_csv(self.path).iloc[:len(pairs)].copy()
        frame["Date"] = pd.date_range(end="2022-03-24", periods=45).append(
            pd.date_range("2022-03-25", periods=66)).strftime("%d/%m/%Y")
        frame[["TS_6", "TS_7"]] = pairs
        def report():
            return analyze(frame.to_csv(index=False).encode(), "synthetic-star-eras.csv", verified_star_dates=True)
        results = [r for r in report()["tests"] if r["pool"] == "star"]
        self.assertEqual(len(results), 26)
        for r in results:
            np.testing.assert_allclose(r["observed"], r["expected"], atol=1e-12)
            self.assertEqual(r["p_raw"], 1.)
        frame.loc[45:, "TS_6"] = 1
        planted = report()
        self.assertIn("star ball 1 (2/12)", planted["conclusion"])
        star = next(r for r in planted["tests"] if r["pool"] == "star" and r["era"] == "2/12"
                    and r["kind"] == "ball" and r["target"] == 1)
        self.assertEqual((star["observed"], star["expected"]), (66, 11))
        self.assertLess(star["p_adjusted"], .05)
        frame.loc[44, "TS_7"] = 11
        invalid = report()["tests"]
        self.assertEqual(len(invalid), 81)
        self.assertTrue(all(r["p_raw"] is None and "dates or star numbers" in r["conclusion"]
                            for r in invalid if r["era"] == "2/10"))
        self.assertTrue(all(r["p_raw"] is not None for r in invalid if r["era"] != "2/10"))
        frame.loc[45, "TS_7"] = 13
        self.assertTrue(all((r["p_raw"] is None) == (r["pool"] == "star") for r in report()["tests"]))

    def test_public_cli_privacy_opt_in_and_overwrite_refusal(self):
        frame = pd.read_csv(self.path)
        frame["Date"] = pd.date_range("2022-03-25", periods=len(frame)).strftime("%d/%m/%Y")
        frame.to_csv(self.path, index=False)
        default = analyze(self.path.read_bytes(), self.path.name)
        self.assertFalse(default["verified_star_dates"])
        self.assertTrue(all(r["p_raw"] is None for r in default["tests"] if r["pool"] == "star"))
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))
        def invoke(output, *flags):
            return subprocess.run([sys.executable, "-m", "dynamix.fairness", "--input", self.path.name,
                                   "--output", output, *flags], cwd=self.path.parent,
                                   env=env, text=True, capture_output=True, timeout=60)
        for enabled in (False, True):
            target = self.path.with_name(f"report-{enabled}.json")
            run = invoke(target.name, *(["--verified-star-dates"] if enabled else []))
            self.assertEqual((run.returncode, run.stdout.strip(), run.stderr), (0, "Fairness report written.", ""))
            saved = target.read_bytes()
            report = json.loads(saved)
            self.assertEqual(report["verified_star_dates"], enabled)
            self.assertTrue(all((r["p_raw"] is not None) == enabled for r in report["tests"] if r["era"] == "2/12"))
            target.write_bytes(b"existing private report")
            refused = invoke(target.name)
            self.assertEqual(refused.returncode, 2)
            self.assertEqual(target.read_bytes(), b"existing private report")
        self.path.write_text("Date,TS_1\nPRIVATE_SENTINEL,1\n", encoding="utf-8")
        bad = invoke("bad.json")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, "")
        self.assertEqual(bad.stderr.strip(), "Fairness report unavailable. Check the input format and use a new output path.")

    def test_sparse_tail_and_malformed(self):
        frame = pd.read_csv(self.path).iloc[:1].copy()
        report = analyze(frame.to_csv(index=False).encode(), "one.csv")
        first = report["tests"][0]
        self.assertAlmostEqual(first["expected"][0], .1)
        self.assertEqual(first["expected"][-1], 0.)
        self.assertTrue(0 < first["p_raw"] <= 1)
        frame["TS_2"] = frame["TS_1"] = 2
        with self.assertRaisesRegex(ValueError, "draw order"):
            analyze(frame.to_csv(index=False).encode(), "invalid.csv")

    def test_seeded_fair_main_and_star_counts_against_direct_csv_tally(self):
        from math import comb

        fair = self.path.with_name("fair-14001.csv")
        generate(fair, 200, 14001)
        frame = pd.read_csv(fair)
        frame["Date"] = pd.date_range("2022-03-25", periods=len(frame)).strftime("%d/%m/%Y")
        report = analyze(frame.to_csv(index=False).encode(), fair.name, verified_star_dates=True)
        for r in report["tests"]:
            if r["era"] == "2/10":
                self.assertIsNone(r["p_raw"])
                continue
            main = r["pool"] == "main"
            N, m, offset = (50, 5, 0) if main else (12, 2, 5)
            if r["kind"] == "ball":
                count = sum(r["target"] in row for row in frame.iloc[:, 1+offset:1+offset+m].values)
                self.assertEqual(r["observed"], count)
                self.assertEqual(r["expected"], 200*m/N)
            else:
                counts = frame[r["target"]].value_counts()
                k = int(r["target"].split("_")[1]) - offset
                for x in range(1, N+1):
                    self.assertEqual(r["observed"][x-1], counts.get(x, 0))
                    self.assertAlmostEqual(r["expected"][x-1],
                                           200*comb(x-1, k-1)*comb(N-x, m-k)/comb(N, m))
