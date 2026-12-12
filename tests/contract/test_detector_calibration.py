"""Operator units and fair-stream compatibility for planted histories."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dynamix import constants
from dynamix.data_utils import read_draw_csv, validate_draw_frame
from dynamix.demo import generate
from dynamix import detector_status
from dynamix.detector_calibration import economic_detection, InvalidExperiment, summarize_cell
from dynamix.webapp.optimize_results import SummaryView


class PlantedHistory(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_published_fair_bytes(self):
        # Captured by executing demo.py from published parent 0c60fab.
        for seed, digest in (
            (14, "de1a57620f36c3fb04bfa3fce20a21ba7dfdc3aac92c4f6e00a1d0a9a721bc7d"),
            (42, "c44143ff446ad6d51049381f5aae4a6be24929b861cf8a8428d3bc85e91ef637"),
        ):
            target = self.root / f"synthetic-{seed}.csv"
            generate(target, 200, seed, ball=50, weight=1)
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), digest)

    def test_marginals(self):
        target = self.root / "synthetic-marginals.csv"
        generate(target, 100000, 1401, ball=7, weight=1.3)
        raw = read_draw_csv(target)
        main = raw.iloc[:, 1:6]
        stars = raw.iloc[:, 6:8]
        for ball in range(1, 51):
            expected = .13 if ball == 7 else 4.87 / 49
            self.assertAlmostEqual(main.eq(ball).any(axis=1).mean(), expected, delta=.005)
        for star in range(1, 13):
            self.assertAlmostEqual(stars.eq(star).any(axis=1).mean(), 1/6, delta=.005)

    def test_boundary_inputs_pass_ingest(self):
        for ball in (1, 50):
            for weight in (0, 10):
                target = self.root / f"synthetic-{ball}-{weight}.csv"
                generate(target, 200, 1401, ball=ball, weight=weight)
                data = validate_draw_frame(read_draw_csv(target))
                self.assertEqual(len(data), 200)
                self.assertTrue(data.index.is_monotonic_increasing and data.index.is_unique)
                main = data.iloc[:, :5]
                self.assertTrue((main.diff(axis=1).iloc[:, 1:] > 0).all().all())
                self.assertTrue((data.TS_6 < data.TS_7).all())
                self.assertEqual(main.eq(ball).any(axis=1).sum(), 200 if weight else 0)

    def test_seed_controls_planted_history(self):
        copies = []
        for i, seed in enumerate((1401, 1401, 1402)):
            path = self.root / f"synthetic-repeat-{i}.csv"
            generate(path, 200, seed, ball=25, weight=1.3)
            copies.append(path.read_bytes())
        self.assertEqual(copies[0], copies[1])
        self.assertNotEqual(copies[0], copies[2])

    def test_refusals_preserve_destination(self):
        path = self.root / "synthetic.csv"
        for ball, weight in ((0, 1), (51, 1), (True, 1), (1, -0.1), (1, 10.1),
                             (1, float("inf")), (1, float("nan")), (1, True)):
            with self.subTest(ball=ball, weight=weight), self.assertRaises(ValueError):
                generate(path, 200, 14, ball=ball, weight=weight)
            self.assertFalse(path.exists())
        with self.assertRaisesRegex(ValueError, "repository DATA.csv"):
            generate(constants.REPO_ROOT / "DATA.csv", 200, 14, weight=10)
        generate(path, 200, 14, weight=10)
        before = path.read_bytes()
        with self.assertRaises(FileExistsError):
            generate(path, 200, 15, weight=10)
        self.assertEqual(path.read_bytes(), before)


class DetectorEvidence(unittest.TestCase):
    def test_population_and_exposure(self):
        ids = list(range(24))
        observations = [dict(optimizer="greedy", dataset_index=i, tickets_count=1,
                             profit=-2, q_any=.05) for i in ids]
        greedy = dict(sample_status="valid", exposure="matched", actual_tickets=24,
                      evaluated_draws=24, control_tickets_per_draw=1, edge_eur_ci_low=0.,
                      edge_eur_ci_high=0., net_eur=-48., baseline_net_eur=-48.,
                      verdict="NO_EDGE", verdict_reason="Interval includes a nonpositive edge",
                      qany_ece=.05, calibration_available=True)
        control = dict(role="descriptive_control")
        board = dict(greedy=greedy, naive_greedy=control)
        summary = dict(scoreboard=board, results={"greedy": {"rows": 24}},
                       slice={"eval_steps_dataset_index": ids})
        self.assertFalse(economic_detection(summary, observations, ids))
        with self.assertRaisesRegex(InvalidExperiment, "incomplete EVAL"):
            economic_detection(summary, observations[:-1], ids)
        with patch.dict(greedy, verdict="WEAK_EDGE"):
            with self.assertRaisesRegex(InvalidExperiment, "inconsistent U1 verdict"):
                economic_detection(summary, observations, ids)
        for label, reason, ece, high, detected in (
                ("WEAK_EDGE", "Calibration error exceeds the limit", .2, 2., True),
                ("ROBUST_EDGE", "Positive interval within width and calibration limits", .05, 2., True),
                ("UNCERTAIN", "Interval exceeds the width limit", .05, 30., False)):
            with patch.dict(greedy, verdict=label, verdict_reason=reason, qany_ece=ece,
                            edge_eur_ci_low=1., edge_eur_ci_high=high):
                self.assertEqual(economic_detection(summary, observations, ids), detected)
        with patch.dict(board, {"naive_greedy": control}, clear=True):
            with self.assertRaisesRegex(InvalidExperiment, "population"):
                economic_detection(summary, observations, ids)
        with patch.dict(control, verdict="WEAK_EDGE"):
            with self.assertRaisesRegex(InvalidExperiment, "descriptive"):
                economic_detection(summary, observations, ids)
        with patch.dict(greedy, exposure="mismatched"):
            with self.assertRaisesRegex(InvalidExperiment, "exposure"):
                economic_detection(summary, observations, ids)

    def test_crash_is_separate_from_miss(self):
        result = summarize_cell([{"detected": True}, {"detected": False}, {"error": "failed"}])
        self.assertEqual((result["detections"], result["valid"], result["failed"]), (1, 2, 1))
        self.assertFalse(result["meets_target"])
        self.assertIsNone(summarize_cell([{"error": "failed"}])["interval"])
        hit, miss = {"detected": True}, {"detected": False}
        passing = summarize_cell([hit]*4 + [miss])
        self.assertTrue(passing["meets_target"])
        self.assertAlmostEqual(passing["interval"][0], .37553463, places=6)
        self.assertFalse(summarize_cell([hit]*3 + [miss]*2)["meets_target"])
        self.assertFalse(summarize_cell([hit]*4 + [{"error": "failed"}])["meets_target"])

    def test_manifest_covers_both_source_trees(self):
        manifest = detector_status.source_manifest()
        for path in ("dynamix/demo.py", "opt/opt_strategies.py"):
            self.assertIn(path, manifest)
            self.assertEqual(len(manifest[path]), 64)

    def test_evidence_identity_and_historical_caption(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(detector_status, "EVIDENCE", root))
        manifest = {"dynamix/demo.py": "tested"}
        self.enterContext(patch.object(detector_status, "source_manifest", return_value=manifest))
        status = detector_status.instrument_status
        self.assertEqual(status()["state"], "unavailable")
        report = b"synthetic test report"
        (root / "detector_power.md").write_bytes(report)
        pair = root / "pair.json"
        fair = dict(weight=1, history_length=200, seed=14001, inclusions=20, detected=False,
                    greedy=dict(sample_status="valid", exposure="matched", actual_tickets=24,
                                evaluated_draws=24, verdict="NO_EDGE"))
        plant = dict(fair, weight=10, inclusions=200, detected=True,
                     greedy=dict(fair["greedy"], verdict="WEAK_EDGE"))
        record = dict(suite=detector_status.VERSION, tested_profile=detector_status.PROFILE,
                      sources=manifest, power_sha256=hashlib.sha256(report).hexdigest(),
                      completed_at_utc="2026-01-03T05:30:00+00:00", fair=fair, plant=plant)
        pair.write_text(json.dumps(record))
        snapshot = status()
        self.assertEqual((snapshot["state"], snapshot["last_pass"]), ("passed", "2026-01-03"))
        for field, value, state in (("sources", {"dynamix/demo.py": "older"}, "stale"),
                                    ("plant", dict(fair, weight=10, inclusions=200), "pair failed"),
                                    ("plant", dict(plant, detected=False), "unavailable"),
                                    ("fair", dict(plant, weight=1), "pair failed"),
                                    ("tested_profile", "other", "profile mismatch"),
                                    ("power_sha256", "other", "stale")):
            pair.write_text(json.dumps({**record, field: value}))
            self.assertEqual((status()["state"], status()["last_pass"]), (state, None))
        view = SummaryView(ok=True, raw={"detector_calibration": snapshot})
        self.assertIn("2026-01-03", view.detector_caption())
        self.assertIn("unavailable", SummaryView(ok=True).detector_caption())
