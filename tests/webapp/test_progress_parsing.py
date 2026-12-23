# -----------------------
# tests/webapp/test_progress_parsing.py
# -----------------------
"""Regression tests for the webapp progress bar's log parsing.

Covers the three fixes: (1) the real training loop line is a canonical
``progress:`` line with a parseable ``eta=``; (2) the latest progress line
supersedes a stale one (so a finished full-rebuild pass can't pin the bar at
100%); (3) date-like ``d/d/d`` pairs never hijack the fallback; and the coarse
forecast-stage progress lines parse.
"""
from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from dynamix.progress import ProgressEvent, decode_progress, emit_progress, format_progress
from dynamix.webapp import runner


class TestProgressParsingFixes(unittest.TestCase):
    def test_stat_main_loop_line_parses_with_eta(self) -> None:
        # Mirrors the exact format emitted by dynamix.stat's backtest loop.
        line = "[STAT] progress: 5/613 (dataset index=239,   0.8%) | elapsed=0:12 | eta=25:03"
        self.assertEqual(runner.parse_progress(line), (5, 613))
        self.assertEqual(runner.parse_eta(line), "25:03")

    def test_latest_progress_supersedes_stale_rebuild(self) -> None:
        # After the full-rebuild pass hits 100%, the main loop restarts at step 1;
        # the newer progress line must win so the bar doesn't stick at 100%.
        text = (
            "[STAT] Full export rebuild progress: 512/512 (100.0%) | Elapsed:    42.0s\n"
            "[STAT] progress: 3/613 (dataset index=61,   0.5%) | elapsed=0:03 | eta=10:11\n"
        )
        self.assertEqual(runner.parse_progress(text), (3, 613))

    def test_date_like_pairs_are_ignored(self) -> None:
        # A bare date must not be read as progress.
        self.assertIsNone(runner.parse_progress("[STAT] loaded draws through 30/05/2017\n"))
        # A real pair on a date-bearing line is still found.
        text = "processed up to 30/05/2017 — step 7/613\n"
        self.assertEqual(runner.parse_progress(text), (7, 613))

    def test_forecast_stage_progress_parses(self) -> None:
        text = (
            "[OPT][forecast] progress: 4/6 (candidate grid built) | elapsed=0:03\n"
            "[OPT][forecast] progress: 6/6 (report written) | elapsed=0:05\n"
        )
        self.assertEqual(runner.parse_progress(text), (6, 6))


class StructuredProgressTests(unittest.TestCase):
    def test_actual_emitter_round_trip_through_public_parsers(self):
        for eta, expected in ((None, None), (0, "0:00"), (93.9, "1:33"), (3661.875, "1:01:01")):
            with self.subTest(eta=eta), redirect_stdout(io.StringIO()) as capture:
                emit_progress("stat", 12, 40, eta)
                line = capture.getvalue()
                self.assertEqual(decode_progress(line), ProgressEvent("stat", 12, 40, eta))
                self.assertEqual(runner.parse_progress(line), (12, 40))
                self.assertEqual(runner.parse_eta(line), expected)

    def test_mixed_logs_select_fresh_counts_and_eta_together(self):
        text = format_progress("stat-rebuild", 4, 4, 93)
        text += "ordinary output mentions progress: 5/6 | eta=0:30\n"
        text += "warning quoted [OPT][greedy] progress: 5/9 | eta=0:08\n"
        text += "[STAT] progress: 9/8 | eta=0:05\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((4, 4), "1:33"))

        text += "[STAT] progress: 3/8 | eta=0:20\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((3, 8), "0:20"))

        text += format_progress("stat", 3, 8)
        text += "[STAT] progress: 3/8 | eta=0:20\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((3, 8), None))

        text += "[STAT] progress: 1/8 | eta=1:20\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((1, 8), "1:20"))
        text += format_progress("opt-forecast", 1, 6)
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((1, 6), None))

        text += format_progress("opt-walk-forward", 0, 4)
        text += format_progress("opt-greedy", 8, 8, 0)
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((0, 4), None))
        text += format_progress("opt-forecast", 1, 6)
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((1, 6), None))

    def test_canonical_rebuild_bridge_clears_previous_eta(self):
        text = format_progress("stat", 4, 8, 90)
        text += "[STAT] Full export rebuild progress: 1/2 ( 50.0%) | Elapsed:     0.1s\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((1, 2), None))

    def test_legacy_only_keeps_independent_eta_and_fold_precedence(self):
        text = "[OPT][walk-forward] progress: 0/4\n[OPT][greedy] progress: 5/5 | eta=\n0:32\n"
        self.assertEqual((runner.parse_progress(text), runner.parse_eta(text)), ((0, 4), "0:32"))
        quoted = 'eta=\nExample quotes @progress with 3/4\n0:32\n'
        self.assertEqual((runner.parse_progress(quoted), runner.parse_eta(quoted)), (None, None))

    def test_invalid_framing_cannot_fall_back_to_free_text(self):
        bad = (
            'Example: @progress token with progress 3/4 and eta=0:02\r\n'
            '{"message":"progress 5/6, eta=0:05"}\n'
            '2026-12-23 20:00:00 [INFO] stat: {"message":"progress 5/6, eta=0:05"}\n'
            '["progress 8/9 eta=0:09"]\n'
            '@progress {"stage":"stat","current":true,"total":4,"note":"3/4 eta=0:15"}\n'
            '@progress {"stage":"stat","current":3,"note":"3/4"}\n'
            '@progress {"stage":"stat","current":3,"total":4,"eta_s":Infinity}\n'
            '@progress {"stage":"stat","current":3,"total":4}\r'
        )
        self.assertEqual((runner.parse_progress(bad), runner.parse_eta(bad)), (None, None))
        good = format_progress("stat", 1, 6, 20).replace("\n", "\r\n")
        self.assertEqual((runner.parse_progress(good + bad), runner.parse_eta(good + bad)), ((1, 6), "0:20"))
        self.assertEqual((runner.parse_progress(bad + "\n"), runner.parse_eta(bad + "\n")), ((3, 4), None))

    def test_walk_forward_uses_old_outer_marker_and_bounded_display(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "job.log"
            proc = Mock()
            proc.poll.return_value = None
            job = runner.Job(proc, path, ["--validation", "walk-forward"])
            noise = "".join(f"iteration {i}/600\n" for i in range(500))
            inner = format_progress("opt-greedy", 20, 20, 1)
            text = format_progress("opt-walk-forward", 0, 4) + inner + noise
            path.write_text(text, encoding="utf-8")
            view = runner.job_view(job, n_lines=2)
            self.assertEqual((view["state"], view["progress"], view["eta"]), ("running", (0, 4), None))
            self.assertEqual(view["text"].splitlines(), ["iteration 498/600", "iteration 499/600"])
            self.assertEqual(runner.parse_progress(text), (0, 4))

            with path.open("a", encoding="utf-8") as stream:
                stream.write("[OPT][walk-forward] progress: 1/4\n" + inner)
            self.assertEqual(runner.job_view(job, n_lines=1)["progress"], (1, 4))
            with path.open("a", encoding="utf-8") as stream:
                stream.write(format_progress("opt-walk-forward", 4, 4))
            proc.poll.return_value = 7
            view = runner.job_view(job, n_lines=1)
            self.assertEqual((view["state"], view["progress"], view["eta"]), ("failed", (4, 4), None))

            job._windows = True
            job.stop_result = runner.StopResult("unconfirmed", "synthetic stop failure")
            view = runner.job_view(job, n_lines=1)
            self.assertEqual((view["state"], view["progress"]), ("stop_unconfirmed", (4, 4)))
            job.stop_result = runner.StopResult("stopped")
            view = runner.job_view(job, n_lines=1)
            self.assertEqual((view["state"], view["progress"]), ("stopped", (4, 4)))

    def test_recent_read_stops_after_bounded_human_tail(self):
        class ObservedStream(io.BytesIO):
            bytes_read = 0

            def read(self, size=-1):
                data = super().read(size)
                self.bytes_read += len(data)
                return data

        payload = ("earlier human line\n" * 20000 + "a UTF-8 Café\r\n"
                   + format_progress("stat", 4, 5).replace("\n", "\r\n")).encode("utf-8")
        with ObservedStream(payload) as stream:
            lines = list(runner._recent_lines(stream, 1))
            self.assertLess(stream.bytes_read, len(payload) // 10)
        self.assertEqual(lines[0], "a UTF-8 Café\r\n")
        self.assertEqual(runner.parse_progress("".join(lines)), (4, 5))

    def test_ordinary_job_tail_counts_consecutive_terminated_blank_lines(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "job.log"
            proc = Mock()
            proc.poll.return_value = None
            job = runner.Job(proc, path, [])
            human = "[STAT] progress: 2/8 | eta=0:20"
            wire = format_progress("stat", 2, 8, 20).rstrip("\n")
            for newline in ("\n", "\r\n"):
                for lines in ((human, "", "", ""), (human, wire, "", "", "")):
                    with self.subTest(newline=newline, structured=wire in lines):
                        path.write_bytes(newline.join(lines).encode("utf-8"))
                        for n, expected_text in ((1, ""), (2, "\n")):
                            view = runner.job_view(job, n_lines=n)
                            self.assertEqual((view["text"], view["progress"], view["eta"]), (expected_text, None, None))
                        view = runner.job_view(job, n_lines=3)
                        self.assertEqual((view["text"], view["progress"], view["eta"]), (human + "\n\n", (2, 8), "0:20"))


if __name__ == "__main__":
    unittest.main()
