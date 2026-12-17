"""Verify that Windows hard Stop preserves complete, readable saves."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import gzip
import json
import os
from pathlib import Path
import pickle
import runpy
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch

from dynamix.atomic_output import temporary_replacement, write_atomic_text
from dynamix.webapp import runner


_SUMMARY_TIME = datetime(2001, 1, 1)
_HISTORY = "summary_fixture_synthetic-grid_20010101_000000.json"
_CHECKPOINT = "stats_checkpoint_step_42.pkl"


def _write(kind, root, revision):
    if kind == "checkpoint":
        from dynamix.stat import save_checkpoint

        save_checkpoint(root, 42, {"last_step": 42, "fixture_revision": revision})
        return

    from opt.opt_config import OptConfig

    cfg = OptConfig(opt_dir=root, state_dir=root / "State")
    if kind == "forecast":
        from dynamix.entrypoints.orchestrator import _write_forecast_report

        _write_forecast_report(cfg=cfg, opt_run_id="fixture", report={"fixture_revision": revision, "tickets": []})
    elif kind in {"summary", "history"}:
        import pandas as pd
        from opt import opt_diagnostics

        with patch.object(opt_diagnostics, "datetime", wraps=datetime) as clock:
            clock.now.return_value = _SUMMARY_TIME
            opt_diagnostics.write_final_summary(cfg, "fixture", "synthetic-grid", {}, {},
                                                {"fixture_revision": revision}, pd.DataFrame(), pd.DataFrame())
    else:
        from opt.opt_state import save_state

        save_state(cfg, "fixture", {"grid_run_id": "synthetic-" + revision, "stages": {}, "resuming": False})


def _read(path):
    if path.suffix == ".pkl":
        from dynamix.stat import load_checkpoint

        return load_checkpoint(path)
    if path.suffix == ".gz":
        from opt.opt_state import _load_state_from_path

        return _load_state_from_path(path)
    return json.loads(path.read_text(encoding="utf-8"))


def _pause_during_write(kind, target, root):
    # The script entrypoint can import installed product modules but not the checkout's tests package.
    actor = Path(__file__).resolve().parents[1] / "webapp" / "test_windows_runner.py"
    mark_ready = runpy.run_path(str(actor))["_ready"]

    def pause():
        mark_ready("writer", root)
        time.sleep(30)
        raise RuntimeError("The controller did not stop the synthetic writer")

    def matches(path):
        basename = Path(path).name
        return basename in {target, target + ".tmp"} or basename.startswith("." + target + ".")

    def partial_pickle(payload, stream, protocol):
        stream.write(b"\x80")
        stream.flush()
        pause()

    original_open = gzip.open

    def partial_gzip(path, mode="rb", *args, **kwargs):
        if matches(path) and mode == "wb":
            with Path(path).open("wb") as stream:
                stream.write(b"\x1f")
                stream.flush()
                pause()
        return original_open(path, mode, *args, **kwargs)

    original_write = Path.write_text

    def partial_text(path, *args, **kwargs):
        if matches(path):
            with path.open("w", encoding="utf-8") as stream:
                stream.write("{")
                stream.flush()
                pause()
        return original_write(path, *args, **kwargs)

    if kind == "checkpoint":
        from dynamix import stat

        intercept = patch.object(stat.pickle, "dump", partial_pickle)
    elif kind == "state_pickle":
        intercept = patch.object(gzip, "open", partial_gzip)
    else:
        intercept = patch.object(Path, "write_text", partial_text)
    with intercept:
        _write(kind, root, "new")


class TestAtomicReplacement(unittest.TestCase):
    def test_writers_use_distinct_siblings_and_failed_write_keeps_previous_file(self):
        with tempfile.TemporaryDirectory(prefix="dynamix-u11-atomic-") as directory:
            destination = Path(directory) / "summary_current.json"
            destination.write_text("before", encoding="utf-8")
            with temporary_replacement(destination) as first:
                with self.assertRaisesRegex(RuntimeError, "synthetic failure"):
                    with temporary_replacement(destination) as second:
                        self.assertEqual((first.parent, second.parent), (destination.parent, destination.parent))
                        self.assertNotEqual(first, second)
                        second.write_text("incomplete", encoding="utf-8")
                        raise RuntimeError("synthetic failure")
                self.assertFalse(second.exists())
                self.assertEqual(destination.read_text(encoding="utf-8"), "before")
                first.write_text("complete", encoding="utf-8")
            self.assertFalse(first.exists())
            self.assertEqual(destination.read_text(encoding="utf-8"), "complete")


@unittest.skipUnless(os.name == "nt", "requires Windows file sharing semantics")
class TestWindowsReplacementWithReader(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-u11-reader-")))
        self.destination = self.root / "summary_current.json"
        self.destination.write_bytes(b"previous bytes")

    def test_replace_retries_when_reader_releases_destination(self):
        replace = os.replace
        denied = Event()

        def watch_replace(source, destination):
            try:
                replace(source, destination)
            except PermissionError:
                denied.set()
                raise

        with patch("dynamix.atomic_output.os.replace", side_effect=watch_replace), ThreadPoolExecutor(1) as pool:
            with self.destination.open("rb") as reader:
                result = pool.submit(write_atomic_text, self.destination, "complete")
                self.assertTrue(denied.wait(5), "No real replace denial was observed")
                self.assertEqual(reader.read(), b"previous bytes")
            result.result(timeout=5)
        self.assertEqual(self.destination.read_bytes(), b"complete")
        self.assertEqual(list(self.root.iterdir()), [self.destination])

    def test_replace_times_out_with_previous_bytes_and_cleans_sibling(self):
        with ThreadPoolExecutor(1) as pool:
            with self.destination.open("rb") as reader:
                started = time.monotonic()
                result = pool.submit(write_atomic_text, self.destination, "complete")
                with self.assertRaises(PermissionError):
                    result.result(timeout=5)
                self.assertGreaterEqual(time.monotonic() - started, 0.8)
                self.assertEqual(reader.read(), b"previous bytes")
        self.assertEqual(self.destination.read_bytes(), b"previous bytes")
        self.assertEqual(list(self.root.iterdir()), [self.destination])


@unittest.skipUnless(os.name == "nt", "requires native Windows hard Stop")
class TestWindowsInterruptedWriters(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-u11-save-")))
        self.work = self.root / "writer"
        self.work.mkdir()

    def _interrupt(self, kind, target, companion=None):
        import _winapi
        from tests.webapp.test_windows_runner import _creation, _exited, _read_marker, _until

        _write(kind, self.work, "old")
        target = self.work / target
        previous = target.read_bytes()
        previous_value = _read(target)
        log = self.work / "job.log"
        child = [sys.executable, "-B", str(Path(__file__).resolve()), "--u11-writer",
                 kind, target.name, str(self.work)]
        job = runner.start_job(child, log, cwd=self.work)
        marker = self.work / "writer.json"
        witness = None
        try:
            _until(lambda: marker.exists() or runner.returncode(job) is not None, seconds=25)
            self.assertTrue(marker.exists(), log.read_text(encoding="utf-8"))
            pid, created = _read_marker(marker)
            witness = _winapi.OpenProcess(0x00101000, False, pid)
            self.assertEqual(_creation(witness), created)
            self.assertFalse(_exited(witness))
            self.assertEqual(runner.stop_job(job).status, "stopped")
            self.assertTrue(_exited(witness))
            self.assertEqual(target.read_bytes(), previous, f"{target.name} lost its last complete write")
            self.assertEqual(_read(target), previous_value)
            if companion is not None:
                self.assertEqual(_read(self.work / companion)["grid_run_id"], "synthetic-new")
            log.rename(self.work / "renamed.log")
            self.work.rename(self.root / "renamed-writer")
        finally:
            runner.stop_job(job)
            if witness is not None:
                _winapi.CloseHandle(witness)

    def test_training_checkpoint_survives_interrupted_same_step_replacement(self):
        self._interrupt("checkpoint", Path(_CHECKPOINT))

    def test_optimizer_current_summary_survives_interrupted_replacement(self):
        self._interrupt("summary", Path("summary_current.json"))

    def test_optimizer_historical_summary_survives_interrupted_replacement(self):
        self._interrupt("history", Path(_HISTORY))

    def test_forecast_report_survives_interrupted_replacement(self):
        self._interrupt("forecast", Path("State/fixture/forecast.json"))

    def test_optimizer_resume_pickle_survives_interrupted_replacement(self):
        self._interrupt("state_pickle", Path("State/fixture/state.pkl.gz"))

    def test_optimizer_metadata_survives_after_new_resume_pickle_publishes(self):
        self._interrupt("state_meta", Path("State/fixture/state.json"), Path("State/fixture/state.pkl.gz"))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--u11-writer"]:
        _pause_during_write(sys.argv[2], sys.argv[3], Path(sys.argv[4]))
    else:
        unittest.main()
