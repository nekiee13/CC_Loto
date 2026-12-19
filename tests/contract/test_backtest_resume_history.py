import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from dynamix import stat
from dynamix.coverage_map import ResumeHistoryError, training_segment, validate_resume_history


class BacktestResumeHistory(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stats = root / "stats"
        self.exports = root / "reports" / "grid"
        self.enterContext(patch.multiple(
            stat, MIN_STAT_HISTORY=1, MODEL_NAMES=["naive-last"], DEFAULT_STATS_DIR=self.stats,
            OUTPUT_REPORTS_DIR=self.exports.parent, EXPORT_ROOT_DIR=self.exports,
            STATS_EXPORT_GRID_DEFAULT=True, TRAINING_WINDOW_ROUNDS=0,
        ))
        self.enterContext(patch.object(stat, "_setup_stat_logging", return_value=root / "log"))
        self.enterContext(patch.object(stat.DU, "ensure_output_dirs"))
        self.load = self.enterContext(patch.object(stat.DU, "load_lottery_data"))
        self.exporter = self.enterContext(patch.object(stat, "CandidateGridExporter"))
        self.forecast = self.enterContext(patch.object(
            stat, "ProcessPoolExecutor", side_effect=AssertionError("Forecast started before the resume refusal."),
        ))
        self.results = self.enterContext(patch.object(stat, "print_results"))

    def draws(self, count, revision="original"):
        frame = pd.DataFrame(
            [[2, 3, 4, 5, 6, 2, 3]] * count,
            index=pd.date_range("2020-01-01", periods=count),
            columns=stat.TS_LIST,
        )
        if revision == "corrected":
            frame.iloc[0, 0] = 1
        frame.attrs["input_csv_sha256"] = hashlib.sha256(f"{revision}:{count}".encode()).hexdigest()
        return frame

    def segment(self, frame, history, first, last):
        return {**training_segment(frame, history, first), "last_step": last}

    def assert_refused(self, current, *, last_step, history, reason):
        state = {
            "forecast_identity": {"models": ["naive-last"], "warmup": 1, "frequency_seed": None},
            "last_step": last_step,
            "training_window_rounds": 0,
        }
        if history is not None:
            state["training_segments"] = history
        stat.save_checkpoint(self.stats, last_step, state)
        path = stat.checkpoint_path(self.stats, last_step)
        before = path.read_bytes()
        self.load.return_value = (None, None, current)
        with patch.object(stat, "save_checkpoint") as save:
            with self.assertRaisesRegex(ResumeHistoryError, reason + r".*without --resume") as caught:
                stat.run_statistics("latest", "full")
            save.assert_not_called()
        self.assertIn(path.name, str(caught.exception))
        self.exporter.assert_not_called()
        self.forecast.assert_not_called()
        self.results.assert_not_called()
        self.assertFalse(self.exports.exists())
        self.assertEqual(path.read_bytes(), before)

    def test_completed_checkpoint_refuses_correction_and_truncation(self):
        first = self.segment(self.draws(3), [], 1, 2)
        for current in (self.draws(3, "corrected"), self.draws(1)):
            with self.subTest(rows=len(current)):
                self.assert_refused(current, last_step=2, history=[first], reason="past draws changed")

    def test_already_mixed_checkpoint_refuses_clean_append(self):
        first = self.segment(self.draws(3), [], 1, 1)
        changed = self.segment(self.draws(4, "corrected"), [first], 2, 2)
        tail = self.segment(self.draws(5, "corrected"), [first, changed], 3, 3)
        history = [first, changed, tail]
        current = self.draws(6, "corrected")
        self.assertEqual(training_segment(current, history, 4)["relationship"], "added draws")
        self.assert_refused(current, last_step=3, history=history, reason="already contains mixed draw histories")

    def test_legacy_and_later_unverified_segments_refuse_clean_append(self):
        legacy = {"first_step": 1, "last_step": 1, "relationship": "unknown"}
        continued = self.segment(self.draws(3), [legacy], 2, 2)
        tail = self.segment(self.draws(4), [legacy, continued], 3, 3)
        history = [legacy, continued, tail]
        current = self.draws(5)
        self.assertEqual(training_segment(current, history, 4)["relationship"], "added draws")
        for segments in (None, history):
            with self.subTest(legacy_continued=segments is not None):
                self.assert_refused(current, last_step=3, history=segments, reason="verifiable draw history")

    def test_incomplete_ledger_cannot_cover_a_later_checkpoint(self):
        first = self.segment(self.draws(4), [], 1, 2)
        self.assert_refused(self.draws(5), last_step=3, history=[first], reason="verifiable draw history")

    def test_malformed_ledger_is_unverifiable(self):
        first = self.segment(self.draws(3), [], 1, 1)
        current = self.draws(4)
        second = self.segment(current, [first], 2, 3)
        for field, value in (("first_step", 3), ("last_step", 4),
                             ("input_csv_sha256", "invalid"), ("parsed_sha256", "invalid")):
            with self.subTest(field=field):
                broken = {**second, field: value}
                with self.assertRaisesRegex(ResumeHistoryError, "verifiable draw history"):
                    validate_resume_history(current, [first, broken], 1, broken["last_step"])
