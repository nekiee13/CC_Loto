import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from dynamix import insights_report as report, viz
from dynamix.webapp.optimize_results import PermutationEvidence, load_summary
from opt.opt_permutation import summarize


IDENTITY = "synthetic-luck-identity"


def valid(edge):
    return dict(status="valid", edge_eur=edge, reason=None)


def fixture(directory, name="summary_synthetic_luck.json", observed=10):
    path = directory / name
    data = dict(opt_run_id="synthetic-luck", comparator_version="fixture",
                permutation_experiment_identity=IDENTITY,
                scoreboard={"greedy": {"edge_eur": observed}, "analytic_reference": {"role": "descriptive_control"}})
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def control(directory, name, stamp, *, row=None, comparator="fixture", identity=IDENTITY):
    if row is None:
        row = summarize(valid(10), [valid(value) for value in (-5, 0, 10, 20)])
    data = dict(control="permutation", scientific={
        "experiment": {"identity": identity, "comparator_version": comparator},
        "master_seed": 410, "replicates": row["planned"],
        "scoreboard": {"greedy": row, "analytic_reference": row},
    })
    path = directory / name
    path.write_text(json.dumps(data), encoding="utf-8")
    os.utime(path, ns=(stamp, stamp))
    return path


class LuckCheck(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reports = self.root / "Output/Reports"
        self.opt = self.reports / "Optimization"
        self.opt.mkdir(parents=True)

    def test_newest_match_owns_result_and_equal_time_order(self):
        path = fixture(self.opt)
        stamp = 1_700_000_000_000_000_000
        older = control(self.opt, "control_a.json", stamp, comparator="older")
        newest = control(self.opt, "control_z.json", stamp)
        control(self.opt, "control_other.json", stamp + 100_000_000, identity="another-grid")
        damaged = self.opt / "control_damaged.json"
        damaged.write_text("{", encoding="utf-8")
        os.utime(damaged, ns=(stamp - 100_000_000,) * 2)
        os.utime(older, ns=(stamp - 200_000_000,) * 2)
        first = load_summary(path)
        self.assertEqual(first.permutation_rows["greedy"]["permutation_p"], .6)
        os.utime(older, ns=(stamp,) * 2)
        view = load_summary(path)
        self.assertIn("Matching controls: 2", view.permutation_status)
        self.assertEqual(view.permutation_rows["greedy"]["permutation_p"], .6)
        run = report.attach_permutation(report.read_run(path), self.opt)
        self.assertEqual(run.permutation.source, newest.name)
        self.assertEqual(run.permutation.digest, hashlib.sha256(newest.read_bytes()).hexdigest())

        control(self.opt, older.name, stamp)
        control(self.opt, newest.name, stamp, comparator="wrong")
        view = load_summary(path)
        self.assertFalse(view.permutation_rows)
        self.assertIn("invalid", view.permutation_status)
        self.assertIn("Matching controls: 2", view.permutation_status)

    def test_reader_rejects_bad_edges_and_handles_disappearing_files(self):
        path = fixture(self.opt)
        stamp = 1_700_000_000_000_000_000
        older = control(self.opt, "control_older.json", stamp)
        row = summarize(valid(10), [valid(0), dict(status="failed", edge_eur=None, reason="fixture failure")])
        row["shuffled"][0]["edge_eur"] = None
        lost = control(self.opt, "control_newest.json", stamp + 100_000_000, row=row)
        view = load_summary(path)
        self.assertFalse(view.permutation_rows)
        self.assertIn("invalid", view.permutation_status)
        saved_read = Path.read_bytes

        def read(p):
            if p == lost:
                raise FileNotFoundError(p)
            return saved_read(p)

        with patch.object(Path, "read_bytes", read):
            run = report.attach_permutation(report.read_run(path), self.opt)
        self.assertEqual(run.permutation.source, older.name)
        self.assertIn("Matching controls: 1", run.permutation.status)

    def test_partial_control_rejects_nonfinite_edges_and_inconsistent_tail(self):
        path = fixture(self.opt)
        stamp = 1_700_000_000_000_000_000
        failed = dict(status="failed", edge_eur=None, reason="fixture failure")
        unavailable = dict(status="unavailable", edge_eur=None, reason="fixture observation")
        for observed, edge in ((valid(10), float("nan")), (unavailable, None)):
            with self.subTest(observed=observed["status"], edge=edge):
                row = summarize(observed, [valid(0), failed])
                row["shuffled"][0]["edge_eur"] = edge
                control(self.opt, "control_bad_edge.json", stamp, row=row)
                view = load_summary(path)
                self.assertFalse(view.permutation_rows)
                self.assertIn("invalid", view.permutation_status)
        for field in ("tail_count", "tie_count"):
            with self.subTest(field=field):
                row = summarize(valid(10), [valid(10), failed])
                row[field] = 0
                control(self.opt, "control_bad_edge.json", stamp, row=row)
                view = load_summary(path)
                self.assertFalse(view.permutation_rows)
                self.assertIn("invalid", view.permutation_status)

    def test_complete_row_requires_complete_status_and_numeric_p(self):
        path = fixture(self.opt)
        stamp = 1_700_000_000_000_000_000
        for field, value in (("status", "incomplete"), ("permutation_p", None), ("permutation_p", True)):
            with self.subTest(field=field, value=value):
                row = summarize(valid(10), [valid(10)] * 4)
                row[field] = value
                control(self.opt, "control_bad_row.json", stamp, row=row)
                view = load_summary(path)
                self.assertFalse(view.permutation_rows)
                self.assertIn("invalid", view.permutation_status)

    def test_permutation_arm_cannot_use_an_ordinary_control(self):
        path = fixture(self.opt)
        control(self.opt, "control_for_observed_run.json", 1_700_000_000_000_000_000)
        self.assertIn("greedy", load_summary(path).permutation_rows)
        summary = json.loads(path.read_bytes())
        summary["grid_fingerprint"] = {"permutation_arm": "synthetic-arm"}
        path.write_text(json.dumps(summary), encoding="utf-8")
        view = load_summary(path)
        self.assertFalse(view.permutation_rows)
        run = report.attach_permutation(report.read_run(path), self.opt)
        panel, = viz.permutation_histograms({"summary": run.summary, "permutation": run.permutation})
        self.assertIsInstance(panel, viz.Unavailable)
        self.assertIn("requires an ordinary optimizer summary", panel.reason)
        self.assertEqual(panel.reason, view.permutation_status)

    def test_histogram_caps_bins_without_losing_shuffles(self):
        path = fixture(self.opt)
        row = summarize(valid(10), [valid(i) for i in range(1601)])
        control(self.opt, "control_many_shuffles.json", 1_700_000_000_000_000_000, row=row)
        run = report.attach_permutation(report.read_run(path), self.opt)
        panel, = viz.permutation_histograms({"summary": run.summary, "permutation": run.permutation})
        self.assertEqual(len(panel.frame), 40)
        self.assertEqual(len(panel.figure.data[0].y), 40)
        self.assertEqual(sum(panel.figure.data[0].y), 1601)
        self.assertEqual(panel.frame["Upper edge EUR"].iloc[-1], 1600)

    def test_chart_bins_marker_stored_p_and_partial_results(self):
        path = fixture(self.opt)
        stamp = 1_700_000_000_000_000_000
        control(self.opt, "control_synthetic.json", stamp)
        run = report.attach_permutation(report.read_run(path), self.opt)
        panel, = viz.permutation_histograms({"summary": run.summary, "permutation": run.permutation})
        fig = panel.figure
        self.assertEqual(panel.title, "Luck check · greedy")
        self.assertEqual(list(fig.data[0].y), [2, 2])
        self.assertEqual(panel.frame["Shuffles"].tolist(), list(fig.data[0].y))
        self.assertEqual(panel.frame["Lower edge EUR"].tolist(), [-5., 7.5])
        self.assertEqual(panel.frame["Upper edge included"].tolist(), [False, True])
        self.assertEqual(fig.layout.shapes[0].x0, 10)
        self.assertIn("Permutation p = 0.6", fig.layout.annotations[0].text)
        self.assertIn("Smallest possible p at K=4 for a complete control is 0.2.", panel.evidence)
        self.assertIn("no adjustment", panel.evidence)
        self.assertIn("2 shuffled edges reached or exceeded", panel.evidence)
        self.assertIn("1 tied", panel.evidence)
        self.assertIn("SHA-256 " + run.permutation.digest, report.render_html(run, [panel]))

        # A sentinel at the renderer boundary distinguishes reading a stored value from recalculating it.
        rows = dict(greedy=dict(run.permutation.rows["greedy"], permutation_p=.73),
                    analytic_reference=run.permutation.rows["greedy"])
        snapshot = PermutationEvidence(rows, "fixture")
        rendered, = viz.permutation_histograms({"summary": run.summary, "permutation": snapshot})
        self.assertIn("Permutation p = 0.73", rendered.figure.layout.annotations[0].text)

        partial = summarize(valid(10), [valid(0), dict(status="failed", edge_eur=None, reason="fixture failure"),
                                        dict(status="unavailable", edge_eur=None, reason="underfilled")])
        partial["permutation_p"] = .9
        rendered, = viz.permutation_histograms({"summary": run.summary,
                                               "permutation": PermutationEvidence({"greedy": partial}, "fixture")})
        self.assertIn("Permutation p unavailable", rendered.evidence)
        self.assertNotIn("0.9", rendered.figure.layout.annotations[0].text)
        self.assertIn("1 of 3 shuffles valid", rendered.evidence)
        self.assertIn("1 failed, 1 unavailable", rendered.evidence)
        self.assertEqual(list(rendered.figure.data[0].y), [1])

    def test_all_ties_zero_edge_and_command_line_report_snapshots(self):
        path = fixture(self.opt, observed=0)
        stamp = 1_700_000_000_000_000_000
        row = summarize(valid(0), [valid(0)] * 4)
        first = control(self.opt, "control_ties.json", stamp, row=row)
        run = report.attach_permutation(report.read_run(path), self.opt)
        panel, = viz.permutation_histograms({"summary": run.summary, "permutation": run.permutation})
        self.assertEqual(list(panel.figure.data[0].x), [0])
        self.assertEqual(list(panel.figure.data[0].y), [4])
        self.assertEqual(panel.figure.layout.shapes[0].x0, 0)
        self.assertIn("Permutation p = 1.0", panel.evidence)
        first_report = report.write_report(run, report.prepare_run(run), self.reports)
        before = first_report.read_bytes()

        updated = summarize(valid(0), [valid(-4), valid(0), valid(3)])
        newer = control(self.opt, "control_replacement.json", stamp + 100_000_000, row=updated)
        env = dict(os.environ, DYNAMIX_OUTPUT_DIR=str(self.reports.parent))
        checkout = Path(__file__).resolve().parents[2]
        env["PYTHONPATH"] = os.pathsep.join(map(str, (checkout / "src", checkout)))
        child = subprocess.run([sys.executable, "-m", "dynamix.insights_report", str(path)], cwd=self.root,
                               env=env, capture_output=True, text=True, timeout=90)
        self.assertEqual(child.returncode, 0, child.stderr)
        target = Path(child.stdout.strip().splitlines()[-1])
        self.assertNotEqual(first_report, target)
        self.assertEqual(first_report.read_bytes(), before)
        self.assertIn(newer.name, target.read_text(encoding="utf-8"))
        self.assertIn("Permutation p = 0.75", target.read_text(encoding="utf-8"))
        self.assertEqual(run.permutation.source, first.name)
