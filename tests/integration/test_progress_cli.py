"""Progress emitted by actual CLI jobs using only made-up draws and candidates."""

import json
import os
import pickle
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from dynamix.demo import generate
from dynamix.progress import ProgressEvent, decode_progress
from dynamix.webapp import runner
from tests._builders import SyntheticGridSpec, make_synthetic_statgrid, write_statgrid_run_shards


_REPO = Path(__file__).resolve().parents[2]
_STAT_ARGS = ("--warmup", "198", "--workers", "1")
_TICKET_ARGS = ("--max-tickets", "1", "--shortlist-m", "2", "--beam", "8")
_OPT_ARGS = (*_TICKET_ARGS, "--baseline-seeds", "2")
_FOLDS = ("--validation", "walk-forward", "--fold-train-size", "3", "--fold-eval-size", "2")
_ORCH = "dynamix.entrypoints.orchestrator"
_FAIL_SINK = """
import runpy
import sys
from dynamix import progress

def fail(line, logger):
    raise OSError("injected progress transport failure")

progress._write_progress = fail
module = sys.argv.pop(1)
runpy.run_module(module, run_name="__main__")
"""
_RESUME_STAT = """
import sys
from dynamix import stat

sys.argv.pop(1)
stat.STATS_PROGRESS_EVERY_STEPS = 2
stat.main()
"""
_LIVE_STAT = """
from pathlib import Path
import sys
import time
from dynamix import stat

gate = Path(sys.argv.pop(1))
collect = stat.collect_model_forecasts_for_step

def wait_for_parent(**kwargs):
    until = time.monotonic() + 40
    while not gate.exists():
        if time.monotonic() >= until:
            raise RuntimeError("live progress gate timed out")
        time.sleep(0.02)
    return collect(**kwargs)

stat.collect_model_forecasts_for_step = wait_for_parent
stat.main()
"""


def _events(text):
    return [event for line in text.splitlines(keepends=True)
            if (event := decode_progress(line)) is not None]


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class ProgressCLI(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="dynamix-progress-")))
        self.initial = self.root / "initial.csv"
        self.extended = self.root / "extended.csv"
        generate(self.initial, 200, 42)
        generate(self.extended, 206, 42)

    def _environment(self, output, data):
        return dict(
            os.environ, PYTHONPATH=os.pathsep.join(map(str, (_REPO / "src", _REPO))),
            PYTHONIOENCODING="utf-8", DYNAMIX_MODELS="naive", DYNAMIX_NAIVE_SEED="42",
            HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", DYNAMIX_OUTPUT_DIR=str(output),
            DYNAMIX_MODEL_CACHE_DIR=str(self.root / "cache"), DYNAMIX_DATA_FILE=str(data),
        )

    def _invoke(self, module, *args, output, data=None, bootstrap=None, code=0):
        command = ["-m", module] if bootstrap is None else ["-c", bootstrap, module]
        # Optimizer report paths are relative to its working directory.
        output.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [sys.executable, *command, *args], cwd=output.parent,
            env=self._environment(output, data or self.extended),
            capture_output=True, timeout=90,
        )
        self.assertEqual(result.returncode, code, result.stderr.decode("utf-8", errors="replace"))
        return result.stdout.decode("utf-8", errors="replace")

    def _assert_human_tail_preserved(self, text, *, walk_forward=False):
        lines = text.splitlines(keepends=True)
        latest_by_stage = {event.stage: i + 1 for i, line in enumerate(lines)
                           if (event := decode_progress(line)) is not None}
        self.assertTrue(latest_by_stage)
        command = ["--validation", "walk-forward"] if walk_forward else []
        proc = Mock()
        proc.poll.return_value = None
        mixed_job = runner.Job(proc, self.root / "mixed.log", command)
        legacy_job = runner.Job(proc, self.root / "legacy.log", command)
        for end in (*latest_by_stage.values(), len(lines)):
            mixed = "".join(lines[:end])
            legacy = "".join(line for line in lines[:end] if decode_progress(line) is None)
            mixed_job.log_path.write_bytes(mixed.encode("utf-8"))
            legacy_job.log_path.write_bytes(legacy.encode("utf-8"))
            for n in (1, 2, 200):
                with self.subTest(end=end, n=n):
                    self.assertEqual(runner.tail(mixed_job.log_path, n), runner.tail(legacy_job.log_path, n))
                    actual = runner.job_view(mixed_job, n_lines=n)
                    expected = runner.job_view(legacy_job, n_lines=n)
                    self.assertEqual((actual["state"], actual["text"]), (expected["state"], expected["text"]))
            if walk_forward:
                self.assertEqual(runner.tail(mixed_job.log_path, None), runner.tail(legacy_job.log_path, None))
            self.assertEqual(mixed_job.log_path.read_bytes(), mixed.encode("utf-8"))

    def _assert_human_precedes_record(self, text, stage, label, *, transition_step=None):
        lines = text.splitlines(keepends=True)
        paired = 0
        for index, line in enumerate(lines):
            event = decode_progress(line)
            if event is None or event.stage != stage or event.current == transition_step:
                continue
            with self.subTest(stage=stage, step=event.current):
                self.assertGreater(index, 0)
                self.assertIn(f"{label} progress: {event.current}/{event.total}", lines[index - 1])
            paired += 1
        self.assertGreater(paired, 0)

    def test_stat_replay_and_forecast_use_real_logging_handlers(self):
        output = self.root / "Output"
        text = self._invoke("dynamix.stat", *_STAT_ARGS, output=output, data=self.initial)
        records = _events(text)
        self.assertEqual([(e.stage, e.current, e.total) for e in records], [("stat", 1, 2), ("stat", 2, 2)])
        self.assertEqual(records[-1].eta_s, 0)
        self.assertIn("[STAT] progress: 1/2", text)
        stat_log, = (output / "Logs").glob("stat_*.log")
        file_text = stat_log.read_bytes().decode("utf-8")
        self.assertEqual(_events(file_text), records)
        self._assert_human_precedes_record(file_text, "stat", "[STAT]")
        self._assert_human_precedes_record(text, "stat", "[STAT]")
        self._assert_human_tail_preserved(file_text)
        self._assert_human_tail_preserved(text)

        # A two-step checkpoint resumes at step 3, between scheduled human updates.
        text = self._invoke("dynamix.stat", *_STAT_ARGS, "--resume", "latest",
                            "--statgrid-export", "full", output=output, bootstrap=_RESUME_STAT)
        events = _events(text)
        self.assertEqual(events[:2], [ProgressEvent("stat-rebuild", 1, 2), ProgressEvent("stat-rebuild", 2, 2)])
        self.assertEqual([(e.stage, e.current, e.total) for e in events[2:]],
                         [("stat", step, 8) for step in (3, 4, 6, 8)])
        self.assertNotIn("[STAT] progress: 3/8", text)
        self._assert_human_precedes_record(text, "stat", "[STAT]", transition_step=3)
        self._assert_human_precedes_record(text, "stat-rebuild", "[STAT] Full export rebuild")
        self.assertIn("[STAT] Full export rebuild progress: 2/2", text)
        self._assert_human_tail_preserved(text)
        grid_parent = output / "Reports/Exports/StatGrid"
        export_dir = max(grid_parent.iterdir(), key=lambda path: path.stat().st_mtime_ns)
        forecast = ("--action", "forecast", "--run-id", export_dir.name, *_TICKET_ARGS)
        text = self._invoke(_ORCH, *forecast, output=output)
        self.assertEqual(_events(text), [ProgressEvent("opt-forecast", step, 6) for step in range(1, 7)])
        self._assert_human_precedes_record(text, "opt-forecast", "[OPT][forecast]")
        self.assertIn("[OPT][forecast] progress: 6/6 (report written)", text)
        self._assert_human_tail_preserved(text)
        quiet = self._invoke(_ORCH, *forecast, "--quiet", output=output)
        self.assertEqual(_events(quiet), [])
        self.assertNotIn("progress:", quiet)

    def test_optimizer_strategy_cadence_quiet_and_outer_folds(self):
        output = self.root / "Output"
        write_statgrid_run_shards(make_synthetic_statgrid(SyntheticGridSpec(n_steps=8)),
                                  output / "Reports/Exports/StatGrid/fixture")
        args = ("--action", "optimize", "--run-id", "fixture", "--resume", "none", *_OPT_ARGS)
        text = self._invoke(_ORCH, *args, "--optimizer", "all", "--train-frac", "0.5",
                            "--no-eta", "--progress-every", "3", output=output)
        for stage in ("opt-greedy", "opt-milp", "opt-bandit"):
            self.assertEqual([e for e in _events(text) if e.stage == stage],
                             [ProgressEvent(stage, n, 4) for n in (1, 3, 4, 4)])
        self._assert_human_precedes_record(text, "opt-greedy", "[OPT][greedy]")
        self._assert_human_tail_preserved(text)

        text = self._invoke(_ORCH, *args, "--optimizer", "evo", "--evo-generations", "2",
                            "--evo-pop-size", "2", output=output)
        evo = _events(text)
        self.assertEqual([(e.stage, e.current, e.total) for e in evo],
                         [("opt-evo", 1, 2), ("opt-evo", 2, 2), ("opt-evo", 2, 2)])
        self.assertEqual(evo[-1].eta_s, 0)
        self._assert_human_tail_preserved(text)

        text = self._invoke(_ORCH, *args, "--optimizer", "greedy", *_FOLDS, output=output)
        events = _events(text)
        self.assertEqual(events[0], ProgressEvent("opt-walk-forward", 0, 2))
        self.assertEqual(events[-1], ProgressEvent("opt-walk-forward", 2, 2))
        self.assertEqual([e.current for e in events if e.stage == "opt-walk-forward"], [0, 1, 2])
        self.assertTrue(any(e.stage == "opt-greedy" and e.current == e.total for e in events[1:-1]))
        self._assert_human_precedes_record(text, "opt-walk-forward", "[OPT][walk-forward]")
        self._assert_human_tail_preserved(text, walk_forward=True)

        quiet = self._invoke(_ORCH, *args, "--optimizer", "greedy", "--quiet", *_FOLDS, output=output)
        self.assertEqual(_events(quiet), [])
        self.assertNotIn("progress:", quiet)

    def test_real_stat_child_flushes_an_update_before_forecasting_and_exit(self):
        output = self.root / "Output"
        gate = self.root / "release"
        cmd = [sys.executable, "-c", _LIVE_STAT, str(gate), *_STAT_ARGS]
        with patch.dict(os.environ, self._environment(output, self.initial)):
            job = runner.start_job(cmd, self.root / "live.log", cwd=self.root)
        self.addCleanup(runner.stop_job, job)
        try:
            until = time.monotonic() + 35
            while time.monotonic() < until:
                raw = job.log_path.read_bytes()
                records = _events(raw.decode("utf-8", errors="replace"))
                if records or runner.returncode(job) is not None:
                    break
                time.sleep(0.02)
            self.assertTrue(runner.is_running(job), raw.decode("utf-8", errors="replace"))
            self.assertEqual([(event.stage, event.current, event.total) for event in records], [("stat", 1, 2)])
            view = runner.job_view(job, n_lines=1)
            self.assertEqual((view["state"], view["progress"]), ("running", (1, 2)))
            self.assertNotIn("@progress", view["text"])
            line, = [line for line in raw.splitlines(keepends=True) if b"@progress " in line]
            newline = b"\r\n" if os.name == "nt" else b"\n"
            self.assertTrue(line.endswith(newline), line)
            partial = self.root / "partial.log"
            partial_job = runner.Job(job.proc, partial, job.cmd, _windows=job._windows)
            human = b"[STAT] progress: 5/613 | eta=25:03" + newline
            split = line.index(b"@progress ") + len(b"@prog")
            partial.write_bytes(human + line[:split])
            self.assertEqual(_events(partial.read_bytes().decode("ascii")), [])
            self.assertEqual(runner.tail(partial, 1), [human.decode("ascii").strip()])
            with partial.open("ab") as stream:
                stream.write(line[split:-1])
            self.assertEqual(_events(partial.read_bytes().decode("ascii")), [])
            partial_view = runner.job_view(partial_job, n_lines=1)
            self.assertEqual((partial_view["progress"], partial_view["eta"]), ((5, 613), "25:03"))
            with partial.open("ab") as stream:
                stream.write(line[-1:])
            self.assertEqual(_events(partial.read_bytes().decode("ascii")), records)
            self.assertEqual(runner.job_view(partial_job, n_lines=1)["progress"], (1, 2))
            self.assertEqual(runner.tail(partial, 1), [human.decode("ascii").strip()])
            self.assertEqual(partial.read_bytes(), human + line)
        finally:
            gate.touch()
        until = time.monotonic() + 35
        while runner.is_running(job) and time.monotonic() < until:
            time.sleep(0.02)
        self.assertEqual(runner.returncode(job), 0)

    def test_tail_keeps_unfinished_human_lines_and_unrelated_json(self):
        path = self.root / "human.log"
        lines = [
            'Example: cite @progress {"stage":"stat"}',
            '{"message":"unrelated 3/4"}',
            "2026-12-23 15:00:00 [WARNING] stat: @progress quoted in a warning",
            "unfinished human @prog",
        ]
        for separator in ("\n", "\r\n"):
            with self.subTest(separator=repr(separator)):
                path.write_bytes(separator.join(lines).encode("utf-8"))
                self.assertEqual(runner.tail(path, None), lines)
                self.assertEqual(runner.tail(path, 1), lines[-1:])

    def test_broken_progress_sink_preserves_cli_artifacts_and_audits(self):
        outputs = tuple(self.root / label / "Output" for label in ("normal", "broken"))
        for broken, output in zip((False, True), outputs):
            bootstrap = _FAIL_SINK if broken else None
            text = self._invoke("dynamix.stat", *_STAT_ARGS, output=output, bootstrap=bootstrap)
            self.assertEqual(bool(_events(text)), not broken)
            self.assertIn("[STAT] progress:", text)
            node = output / "Reports/Exports/StatGrid/fixture"
            write_statgrid_run_shards(make_synthetic_statgrid(SyntheticGridSpec(n_steps=8)), node)
            args = ("--action", "optimize", "--run-id", "fixture", "--optimizer", "greedy",
                    "--resume", "none", *_OPT_ARGS)
            for args_for_run in (args, (*args, *_FOLDS)):
                text = self._invoke(_ORCH, *args_for_run, output=output, bootstrap=bootstrap)
                self.assertEqual(bool(_events(text)), not broken)
                self.assertIn("[OPT][greedy] progress:", text)

        def terminal_evidence(output):
            audits = [_read_json(path) for path in (output / "Audits").glob("*/audit.json")]
            return sorted((audit["command"], audit["status"], audit["exit_code"]) for audit in audits)

        expected = [("optimize", "success", 0), ("optimize", "success", 0), ("stat", "success", 0)]
        for output in outputs:
            self.assertEqual(terminal_evidence(output), expected)
        normal, broken = (output / "Reports/Optimization" for output in outputs)
        left, right = (_read_json(path / "summary_current.json") for path in (normal, broken))
        for key in ("results", "scoreboard", "grid_fingerprint"):
            self.assertEqual(left[key], right[key])
        left, right = (_read_json(next(path.glob("walkforward_summary_*.json"))) for path in (normal, broken))
        for key in ("rows", "aggregates", "expanded_grid_sha256"):
            self.assertEqual(left[key], right[key])
        def checkpoint_values(output):
            stable_keys = ("last_step", "stats", "hit_dist", "training_segments", "prediction_ranges")
            return [
                {key: state[key] for key in stable_keys}
                for path in sorted((output / "Stats").glob("stats_checkpoint_*.pkl"))
                if (state := pickle.loads(path.read_bytes()))
            ]

        self.assertTrue(checkpoint_values(outputs[0]))
        self.assertEqual(checkpoint_values(outputs[0]), checkpoint_values(outputs[1]))
