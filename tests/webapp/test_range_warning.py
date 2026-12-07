import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dynamix import constants, stat
from dynamix.entrypoints import stat_report
from dynamix.range_diagnostics import new_range_summary


class RangeWarningTest(unittest.TestCase):
    def test_checkpoint_report_in_real_streamlit_renderer(self):
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(stat, "DEFAULT_STATS_DIR", root))
        self.enterContext(patch.object(constants, "OUTPUT_REPORTS_DIR", root))
        self.enterContext(patch.object(constants, "STATS_RANGE_WARNING_RATE", 0.20))
        self.enterContext(patch.object(sys, "argv", ["stat_report", "--checkpoint", "latest"]))
        state = dict(stats=stat.init_stats(), multi_hit=stat.init_multi_hit_counts(),
                     hit_dist=stat.init_hit_distribution(), overlay_dist=stat.init_overlay_distribution())
        for outside, finite, expect in ((1, 10, False), (2, 10, False), (3, 10, True),
                                       (0, 0, False), (None, None, False)):
            with self.subTest(outside=outside, finite=finite):
                if outside is None:
                    del state["prediction_ranges"]
                else:
                    summary = new_range_summary(["PCE"], ["TS_6"], 1)
                    summary["by_model"]["PCE"]["TS_6"] = {
                        "outside": outside, "finite": finite, "rate": outside / finite if finite else None,
                    }
                    state["prediction_ranges"] = summary
                stat.save_checkpoint(root, 1, state)
                with contextlib.redirect_stdout(io.StringIO()):
                    stat_report.main()
                page = AppTest.from_string(
                    "from dynamix.webapp.app import _render_latest_report\n_render_latest_report()"
                ).run()
                self.assertFalse(page.exception)
                self.assertEqual(len(page.warning), int(expect))
                if expect:
                    self.assertIn("PCE TS_6 exceeds 20.00%", page.warning[0].value)
                if outside is None:
                    self.assertIn("unavailable for this checkpoint", page.code[0].value)
