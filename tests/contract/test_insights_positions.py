import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from dynamix import insights_report as report, viz
from dynamix.demo import generate


HEADER = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
HISTORY = (HEADER + "03/10/2014,1,2,3,4,5,7,8\n"
           "10/10/2014,2,3,4,5,6,1,10\n"
           "24/03/2022,2,3,4,5,6,1,10\n"
           "25/03/2022,3,4,5,6,7,1,12\n"
           "25/03/2022,4,5,6,7,8,1,12\n").encode()


class PositionOdds(unittest.TestCase):
    def test_planted_ball_trace_and_complete_domain(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        csv = root / "synthetic-plant.csv"
        generate(csv, 200, 14001, ball=1, weight=10)
        started = time.monotonic()
        run = report.read_draw_history(csv, csv.read_bytes())
        sections = report.prepare_run(run)
        elapsed = time.monotonic() - started
        main = sections[0]
        self.assertEqual(main.title, "TS_1 · 5/50")
        observed, exact = main.figure.data
        self.assertEqual(list(observed.x), list(range(1, 51)))
        self.assertEqual(list(exact.x), list(observed.x))
        self.assertEqual(list(observed.y), [1.0] + [0.0] * 49)
        self.assertEqual(list(exact.y), main.frame["Exact probability"].tolist())
        self.assertEqual(list(observed.y), main.frame["Observed share"].tolist())
        gaps = [abs(a - b) for a, b in zip(observed.y, exact.y)]
        self.assertAlmostEqual(gaps[0], .9)
        ball_two_probability = math.comb(48, 4) / math.comb(50, 5)
        self.assertAlmostEqual(max(gaps[1:]), ball_two_probability)
        signed = main.frame["Share difference"].tolist()
        self.assertAlmostEqual(signed[0], .9)
        self.assertAlmostEqual(signed[1], -ball_two_probability)
        self.assertEqual([cell[1] for cell in observed.customdata], signed)
        self.assertEqual(list(exact.y[-4:]), [0.0] * 4)
        self.assertEqual(main.frame["Count"].iloc[:2].tolist(), [200, 0])
        self.assertEqual(main.frame["Expected count"].iloc[0], 20)
        self.assertAlmostEqual(main.frame["Single-cell count SD"].iloc[0], math.sqrt(18))
        self.assertIn("chance", main.evidence)
        started = time.monotonic()
        path = report.write_report(run, sections, root / "Output/Reports")
        print(f"U19.3 plant: {elapsed:.3f}s analysis + chart preparation, "
              f"{time.monotonic() - started:.3f}s HTML write, {path.stat().st_size} bytes", flush=True)

    def test_star_eras_early_history_and_invalid_era_are_local(self):
        path = Path("synthetic-mixed-era.csv")
        run = report.read_draw_history(path, HISTORY, verified_star_dates=True)
        sections = {s.title: s for s in report.prepare_run(run)}
        self.assertEqual(run.digest, hashlib.sha256(HISTORY).hexdigest())
        self.assertEqual(run.evidence["draws"], 5)
        self.assertEqual(sections["TS_1 · 5/50"].frame.Count.sum(), 5)
        old = sections["TS_6 · 2/10"]
        new = sections["TS_6 · 2/12"]
        self.assertEqual(old.frame.Count.sum(), 2)
        self.assertEqual(new.frame.Count.sum(), 2)
        self.assertEqual(list(old.figure.data[1].y)[0], .2)
        self.assertAlmostEqual(list(new.figure.data[1].y)[0], 1/6)
        self.assertIn("2/8 star rules applied to 1 draw", sections["Stars · Before 2014-10-10"].reason)
        self.assertEqual(sum(isinstance(s, viz.Section) for s in sections.values()), 9)

        unverified = report.prepare_run(report.read_draw_history(path, HISTORY))
        self.assertEqual(sum(isinstance(s, viz.Section) for s in unverified), 5)
        for data in (HISTORY.replace(b",1,10", b",1,11"), (HEADER + "03/10/2014,1,2,3,4,5,7,8\n").encode()):
            run = report.read_draw_history(path, data, verified_star_dates=True)
            sections = {s.title: s for s in report.prepare_run(run)}
            self.assertIsInstance(sections["Stars · 2/10"], viz.Unavailable)
            self.assertIn("TS_1 · 5/50", sections)

    def test_draw_cli_offline_artifacts_and_source_identity(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        csv = root / "synthetic-era.csv"
        csv.write_bytes(HISTORY)
        report_dir = root / "Output/Reports/Insights"
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, DYNAMIX_OUTPUT_DIR=str(root / "Output"),
                   PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))

        def cli(path, *args):
            return subprocess.run([sys.executable, "-m", "dynamix.insights_report", "--draw-csv", str(path), *args],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=90)

        first = cli(csv)
        second = cli(csv, "--verified-star-dates")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        ordinary, verified = [Path(p.stdout.strip().splitlines()[-1]) for p in (first, second)]
        self.assertEqual(verified.parent, report_dir)
        self.assertNotEqual(ordinary, verified)
        self.assertEqual(verified.parent, ordinary.parent)
        html = verified.read_text(encoding="utf-8")
        self.assertIn("Your numbers against the exact odds", html)
        self.assertIn("TS_6 · 2/12", html)
        self.assertIn("<td>0.2</td>", html)
        self.assertIn("<td>0.4</td>", html)
        self.assertNotIn("<script src=", html)
        self.assertNotIn("Hits over time", html)
        self.assertNotIn("TS_6 · 2/12", ordinary.read_text(encoding="utf-8"))
        self.assertEqual(csv.read_bytes(), HISTORY)
        malformed = root / "synthetic-bad.csv"
        malformed.write_text("invalid\n")
        failed = cli(malformed)
        self.assertEqual(failed.returncode, 1)
        self.assertIn("Check the draw CSV format", failed.stderr)
        self.assertEqual(set(report_dir.glob("*.html")), {ordinary, verified})

        copy = root / "synthetic-copy.csv"
        copy.write_bytes(HISTORY)
        snapshot = report.read_draw_history(copy, copy.read_bytes(), verified_star_dates=True)
        copy_report = report.write_report(snapshot, report.prepare_run(snapshot), root / "Output/Reports")
        self.assertNotEqual(copy_report, verified)
        self.assertEqual(snapshot.digest, hashlib.sha256(HISTORY).hexdigest())
        self.assertIn("synthetic-copy.csv", copy_report.read_text(encoding="utf-8"))

        summary = root / "summary_fixture.json"
        summary.write_text(json.dumps(dict(opt_run_id="synthetic", scoreboard={},
                                           input_csv_sha256=hashlib.sha256(HISTORY).hexdigest())), encoding="utf-8")
        self.assertFalse(any("5/50" in section.title for section in report.prepare_run(report.read_run(summary))))
