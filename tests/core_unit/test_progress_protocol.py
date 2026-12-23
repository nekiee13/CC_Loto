import io
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from dynamix.progress import ProgressEvent, decode_progress, emit_progress, format_progress


class ProgressProtocolTests(unittest.TestCase):
    def test_format_and_round_trip(self):
        line = format_progress("stat", 12, 40, 93)
        self.assertEqual(line, '@progress {"stage":"stat","current":12,"total":40,"eta_s":93}\n')
        self.assertEqual(decode_progress(line), ProgressEvent("stat", 12, 40, 93))
        for eta in (None, 0, 3661.875):
            with self.subTest(eta=eta):
                line = format_progress("opt-greedy", 0, 10, eta)
                self.assertEqual('"eta_s"' in line, eta is not None)
                self.assertEqual(decode_progress(line.replace("\n", "\r\n")), ProgressEvent("opt-greedy", 0, 10, eta))

    def test_rejects_malformed_and_unframed_records(self):
        good = format_progress("stat", 3, 4)
        candidates = [
            good.rstrip("\n"),
            good.replace("\n", "\r"),
            good + good,
            "an example of " + good,
            good.replace("@progress ", ""),
            good.replace('"current":3', '"current":true'),
            good.replace('"current":3', '"current":3.0'),
            good.replace('"current":3', '"current":5'),
            good.replace('"current":3,', ''),
            good.replace('"total":4', '"total":0'),
            good.replace('"total":4', '"total":true'),
            good.replace('"total":4', '"total":4,"total":4'),
            good.replace('"stat"', '"other"'),
            '@progress {"stage":"stat","progress":"3/4"\n',
        ]
        candidates.extend(good.replace("}", f',"{key}":{value}}}') for key, value in [
            ("note", '"3/4"'), ("eta_s", "null"), ("eta_s", "true"), ("eta_s", "-1"),
            ("eta_s", "NaN"), ("eta_s", "Infinity"), ("eta_s", "1e999"), ("eta_s", '"12"'),
        ])
        for line in candidates:
            with self.subTest(line=line):
                self.assertIsNone(decode_progress(line))

    def test_invalid_emitter_inputs_cannot_write(self):
        for args in [
            ("stat\n" + '{"other":"value"}', 1, 2),
            ("stat", True, 2), ("stat", -1, 2), ("stat", 0, 0),
            ("stat", 2, 1), ("stat", 1, 2, float("inf")), ("stat", 1, 2, False),
        ]:
            with self.subTest(args=args), patch("dynamix.progress._write_progress") as write:
                with self.assertRaises(ValueError):
                    format_progress(*args)
                emit_progress(*args)
                write.assert_not_called()

    def test_stdout_gets_one_flushed_write(self):
        stream = Mock(spec=io.TextIOBase)
        with redirect_stdout(stream):
            emit_progress("opt-forecast", 4, 6)
        stream.write.assert_called_once_with(format_progress("opt-forecast", 4, 6))
        stream.flush.assert_called_once_with()

    def test_concurrent_emitters_leave_complete_records(self):
        with redirect_stdout(io.StringIO()) as capture, ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda step: emit_progress("stat", step, 40), range(40)))
        events = [decode_progress(line) for line in capture.getvalue().splitlines(keepends=True)]
        self.assertEqual(len(events), 40)
        self.assertEqual(set(events), {ProgressEvent("stat", step, 40) for step in range(40)})

    def test_sink_error_is_local_and_interrupt_propagates(self):
        with patch("dynamix.progress._write_progress", side_effect=OSError):
            emit_progress("stat", 1, 2)
        with patch("dynamix.progress._write_progress", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                emit_progress("stat", 1, 2)

    def test_backtest_progress_preserves_human_cadence_and_announces_resume(self):
        from dynamix.backtest import _backtest_progress

        fmt_hms = {0.0: "0:00", 2.0: "0:02", 14.0: "0:14", 16.0: "0:16"}.__getitem__
        self.assertEqual(
            _backtest_progress(1, 8, 194, 2.0, 4, fmt_hms, first_in_session=True),
            ("[STAT] progress: 1/8 (dataset index=194,  12.5%) | elapsed=0:02 | eta=0:14", 14.0),
        )
        self.assertIsNone(_backtest_progress(3, 8, 196, 6.0, 4, fmt_hms, first_in_session=False))
        self.assertEqual(_backtest_progress(3, 8, 196, 6.0, 4, fmt_hms, first_in_session=True), (None, 10.0))
        self.assertEqual(
            _backtest_progress(8, 8, 201, 16.0, 4, fmt_hms, first_in_session=False),
            ("[STAT] progress: 8/8 (dataset index=201, 100.0%) | elapsed=0:16 | eta=0:00", 0.0),
        )
