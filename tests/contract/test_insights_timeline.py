import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

from dynamix import insights_report as report, viz


EVENTS = [2, 5, 9, 14, 20, 27, 35, 44, 58]


def fixture():
    # TS_1 changes from hit to near miss to miss. TS_6 fails, skips, then is incomplete.
    # The other model disappears after the third event.
    return dict(version=1, planned=True, events=EVENTS,
                columns=[["GRU", "TS_1"], ["GRU", "TS_6"], ["LSTM", "TS_1"]],
                codes=["000", "000", "000", "135", "245", "265", "555", "555", "555"])


class Timeline(unittest.TestCase):
    def test_planted_break_window_counts_gaps_and_families(self):
        run = report.SavedRun("fixture", "a" * 64, {"backtest_coverage": fixture()}, 0)
        settings = report.TimelineSettings(3, "TS_1")
        _, hits, near = report.prepare_run(run, settings)[:3]
        trace = hits.figure.data[0]
        self.assertEqual(list(trace.x), EVENTS)
        self.assertEqual(list(trace.y), [1, 1, 1, 2/3, 1/3, 0, 0, 0, None])
        self.assertEqual(list(near.figure.data[0].y), [0, 0, 0, 1/3, 1/3, 1/3, 0, 0, None])
        self.assertEqual(list(hits.figure.data[1].y), [1, 1, 1, 1, 1, None, None, None, None])
        self.assertFalse(trace.connectgaps)
        table = hits.frame.query("Model == 'GRU'")
        self.assertEqual(table["Events in window"].tolist(), [1, 2, 3, 3, 3, 3, 3, 3, 3])
        self.assertEqual(table.Eligible.tolist(), [1, 2, 3, 3, 3, 3, 2, 1, 0])
        self.assertEqual(table.Window.tolist(), ["Partial"] * 2 + ["Full"] * 7)
        self.assertEqual(table.Family.unique().tolist(), ["Darts"])
        self.assertIn("planned events", hits.evidence)
        _, pooled, _ = report.prepare_run(run, report.TimelineSettings(3))[:3]
        at_break = pooled.frame.query("Event == 14 and Model == 'GRU'").iloc[0]
        self.assertEqual((at_break.Eligible, at_break.Hits, at_break["Hit rate"]), (5, 4, .8))
        # Events 9, 14, 20, 27 contain two hits, one near miss, two misses
        # and one of each excluded status for GRU across its two positions.
        _, hits4, near4 = report.prepare_run(run, report.TimelineSettings(4))[:3]
        hit_row = hits4.frame.query("Event == 27 and Model == 'GRU'").iloc[0]
        near_row = near4.frame.query("Event == 27 and Model == 'GRU'").iloc[0]
        self.assertEqual((hit_row.Eligible, hit_row.Hits, hit_row["Hit rate"]), (5, 2, 2/5))
        self.assertEqual((near_row.Eligible, near_row["Near misses"], near_row["Near-miss rate"]), (5, 1, 1/5))
        _, short, _ = report.prepare_run(run, report.TimelineSettings(1, "TS_1"))[:3]
        self.assertEqual(list(short.figure.data[0].y), [1, 1, 1, 0, 0, 0, None, None, None])
        run.summary["backtest_coverage"]["planned"] = False
        _, default, _ = report.prepare_run(run)[:3]
        self.assertIn("50 recorded events", default.evidence)
        self.assertEqual(set(default.frame.Window), {"Partial"})
        self.assertEqual(default.frame["Events in window"].max(), 9)
        run.summary["cross_fold_status"] = "fold_component"
        self.assertIn("Fold membership only", report.prepare_run(run)[1].evidence)
        run.summary["grid_fingerprint"] = {"permutation_arm": "synthetic"}
        self.assertIsInstance(report.prepare_run(run)[1], viz.Unavailable)

    def test_grid_directory_link_must_resolve_inside_statgrid(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reports = root / "Reports"
        grids = reports / "Exports/StatGrid"
        grids.mkdir(parents=True)
        outside = root / "external"
        outside.mkdir()
        link = grids / "linked"
        if os.name == "nt":
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", "Reports\\Exports\\StatGrid\\linked",
                                     "external"], cwd=root, capture_output=True, text=True, errors="replace")
            if result.returncode:
                self.skipTest(f"Cannot create test directory junction: {result.stderr.strip()}")
        else:
            try:
                link.symlink_to(outside, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"Cannot create test directory symlink: {exc}")
        self.assertTrue(link.samefile(outside))
        with self.assertRaisesRegex(ValueError, "inside the configured StatGrid folder"):
            report.read_grid(reports, link.name)

    def test_explicit_grid_cli_source_identity_inputs_and_settings(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reports = root / "Output/Reports"
        grids = reports / "Exports/StatGrid"
        rows = [(event, "TS_1", "naive-last", rule, 4.5, 4 if rule in (1, 3, 5, 6) else 5,
                 4 if i >= 3 else 5) for i, event in enumerate(EVENTS) for rule in range(1, 8)]
        df = pd.DataFrame(rows, columns=["dataset_index", "ts", "model", "rounding_id", "pred", "rounded", "true"])
        df["hit"] = df.rounded.eq(df.true).astype(int)
        df["abs_err"] = (df.pred - df.true).abs()
        plain, compressed = grids / "plain", grids / "compressed"
        plain.mkdir(parents=True)
        compressed.mkdir()
        shard = plain / "grid_part_0001.csv"
        df.to_csv(shard, index=False)
        group = df.groupby([c for c in df.columns if c != "rounding_id"], sort=False)
        packed = group.rounding_id.agg(lambda ids: ",".join(map(str, ids))).reset_index(name="rounding_ids")
        packed["rounding_id"] = packed.rounding_ids.str.split(",").str[0]
        packed.to_csv(compressed / "grid_part_0001.csv.gz", index=False)
        def hashes():
            return {p: hashlib.sha256(p.read_bytes()).digest() for p in grids.rglob("*") if p.is_file()}
        before = hashes()
        runs = [report.read_grid(reports, name) for name in ("plain", "compressed")]
        self.assertEqual(runs[0].summary, runs[1].summary)
        self.assertNotEqual(runs[0].digest, runs[1].digest)
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, DYNAMIX_OUTPUT_DIR=str(reports.parent),
                   PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))
        def cli(*args):
            return subprocess.run([sys.executable, "-m", "dynamix.insights_report", *args],
                                  cwd=root, env=env, text=True, errors="replace", capture_output=True, timeout=90)
        paths = []
        for name, window, position in (("plain", "3", "TS_1"), ("plain", "50", "TS_1"),
                                       ("compressed", "3", "TS_1")):
            p = cli("--grid", name, "--window", window, "--position", position)
            self.assertEqual(p.returncode, 0, p.stderr)
            path = Path(p.stdout.strip().splitlines()[-1])
            html = path.read_text(encoding="utf-8")
            self.assertIn(f"Timeline window {window} events · {position}", html)
            self.assertIn(f"StatGrid {name}", html)
            self.assertIn("<td>0.6666666666666666</td>", html)
            paths.append(path)
        self.assertEqual(len(set(paths)), 3)
        for invalid in ("0", "-1", "2.5"):
            self.assertNotEqual(cli("--grid", "plain", "--window", invalid).returncode, 0)
        self.assertNotEqual(cli("--grid", "../outside").returncode, 0)
        self.assertEqual(hashes(), before)
        df.assign(pred=4.75).to_csv(shard, index=False)
        self.assertNotEqual(runs[0].digest, report.read_grid(reports, "plain").digest)
