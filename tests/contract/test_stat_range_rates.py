import contextlib
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pandas as pd

from dynamix import candidate_grid, constants, stat
from dynamix.entrypoints import stat_report
from dynamix.webapp import report_io


class StatRangeRates(unittest.TestCase):
    def test_persisted_original_observations_across_resume_and_replay(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        reports = root / "reports"
        stats = root / "stats"
        self.enterContext(patch.multiple(stat, MIN_STAT_HISTORY=1, DEFAULT_STATS_DIR=stats,
                                        OUTPUT_REPORTS_DIR=reports, EXPORT_ROOT_DIR=reports / "grid",
                                        STATS_EXPORT_GRID_DEFAULT=True, TRAINING_WINDOW_ROUNDS=0))
        self.enterContext(patch.object(constants, "OUTPUT_REPORTS_DIR", reports))
        self.enterContext(patch.object(stat, "_setup_stat_logging", return_value=root / "log"))
        self.enterContext(patch.object(stat.DU, "ensure_output_dirs"))
        self.enterContext(patch.object(stat, "ProcessPoolExecutor", return_value=contextlib.nullcontext(None)))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        draws = pd.DataFrame([[2, 3, 4, 5, 6, 2, 3]] * 4, columns=constants.TS_COLUMNS)
        load = self.enterContext(patch.object(stat.DU, "load_lottery_data"))

        def prediction(args):
            ts, history, _ = args
            i = len(history) - 1
            values = {}
            if ts == "TS_1":
                values = {"PCE": [50.1, 50.0, float("nan")][i], "DynaMix": 3.0}
            if ts == "TS_6":
                values = {"PCE": [0.9, 1.0, 12.1][i], "DynaMix": 12.0}
            return ts, values, []

        worker = self.enterContext(patch.object(candidate_grid, "_forecast_single_series", side_effect=prediction))

        def run(length, resume, mode, dedupe=False):
            frame = draws.iloc[:length].copy()
            frame.attrs["input_csv_sha256"] = hashlib.sha256(str(length).encode()).hexdigest()
            load.return_value = (None, None, frame)
            stat.run_statistics(resume, mode, dedupe)
            return stat.load_checkpoint(stat.find_latest_checkpoint(stats))

        first = run(2, None, "incremental")
        self.assertEqual(first["prediction_ranges"]["by_model"]["PCE"]["TS_1"],
                         {"outside": 1, "finite": 1, "rate": 1.0})
        second = run(3, "latest", "incremental")
        self.assertEqual(second["prediction_ranges"]["by_model"]["PCE"]["TS_1"],
                         {"outside": 1, "finite": 2, "rate": 0.5})
        worker.reset_mock()
        final = run(4, "latest", "full", dedupe=True)
        self.assertEqual(worker.call_count, 3 * 7)  # two replayed steps, one original
        summary = final["prediction_ranges"]
        cells = summary["by_model"]
        self.assertEqual(cells["PCE"]["TS_1"], {"outside": 1, "finite": 2, "rate": 0.5})
        self.assertEqual(cells["PCE"]["TS_6"], {"outside": 2, "finite": 3, "rate": 2 / 3})
        for ts in ("TS_1", "TS_6"):
            self.assertEqual(cells["DynaMix"][ts], {"outside": 0, "finite": 3, "rate": 0})
        self.assertEqual(cells["PCE"]["TS_7"], {"outside": 0, "finite": 0, "rate": None})
        self.assertEqual(final["error_counts"]["non_finite_predictions"], 1)
        self.assertEqual(run(4, "latest", "full", dedupe=True)["prediction_ranges"], summary)

        self.enterContext(patch.object(sys, "argv", ["stat_report", "--checkpoint", "latest"]))
        stat_report.main()
        text = report_io.read_report(report_io.latest_report())
        self.assertIn("PCE TS_6: 2/3 outside", text)
        self.assertIn("Prediction range warning: PCE TS_1", text)
        self.assertNotIn("50.1", text.split("Raw prediction ranges", 1)[1].split("PCE TS_7", 1)[0])

        # Older range-reporting data may be absent even when draw history is verified.
        del second["prediction_ranges"]
        stat.save_checkpoint(stats, 2, second)
        resumed = run(4, "2", "none")["prediction_ranges"]
        self.assertEqual(resumed["first_measured_index"], 3)
        self.assertEqual(resumed["by_model"]["PCE"]["TS_6"], {"outside": 1, "finite": 1, "rate": 1})
