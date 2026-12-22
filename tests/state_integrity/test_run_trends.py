import csv
import io
from contextlib import redirect_stderr
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from dynamix import run_audit, run_trends
from dynamix.webapp.audit_results import read_history


def _record(number, *, command="stat", status="success", start=0, end=1, duration=5, workload=100):
    return dict(schema_version=1, attempt_id=f"{number:032x}", command=command, status=status,
                started_utc=f"2026-01-02T10:{start:02}:00+00:00",
                ended_utc=f"2026-01-02T10:{end:02}:00+00:00" if end is not None else None,
                duration_seconds=duration, work_units=workload, warning_count=0, grid_rows=20,
                arguments={"resume": False, "export": "full", "dedupe": False},
                selected_families=["Naive"], stages={"backtest": 4.5})


class TrendPublicationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stat = self.root / "stat-output"
        self.enterContext(patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.stat)}))
        self.destination = self.stat / "trends.csv"

    def audit(self, record):
        output = self.stat if record["command"] == "stat" else self.root / "Output"
        folder = output / "Audits" / record["attempt_id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "audit.json").write_text(json.dumps(record), encoding="utf-8")

    def rows(self):
        with self.destination.open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    def child(self, script):
        checkout = Path(__file__).resolve().parents[2]
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(map(str, (checkout / "src", checkout))))
        process = subprocess.Popen([sys.executable, "-c", script], cwd=self.root, env=env)
        self.addCleanup(process.wait, 15)
        return process

    def wait_for(self, marker):
        deadline = time.monotonic() + 10
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(.025)
        self.assertTrue(marker.exists(), marker.name)

    def test_terminal_rows_only_across_roots_and_idempotent_rebuild(self):
        for record in (_record(1), _record(2, status="failed"), _record(3, command="optimize", status="stopped"),
                       _record(4, status="running", end=None)):
            record["private-sentinel"] = "draw-value-sentinel"
            self.audit(record)
        run_trends.reconcile(self.root)
        original = self.destination.read_bytes()
        self.assertNotIn(b"sentinel", original)
        with patch.object(run_trends, "write_atomic_text") as replace:
            run_trends.reconcile(self.root)
        replace.assert_not_called()
        rows = self.rows()
        self.assertEqual([row["status"] for row in rows], ["success", "failed", "stopped"])
        self.assertEqual([row["attempt_id"] for row in rows], [f"{n:032x}" for n in (1, 2, 3)])
        self.assertEqual((rows[0]["backtest_seconds"], rows[0]["grid_rows"], rows[0]["warning_count"]), ("4.5", "20", "0"))

    def test_publishers_serialize_the_scan_and_preserve_both_rows(self):
        self.audit(_record(1))
        first = self.child("""
from pathlib import Path
import time
from dynamix import run_trends
original = run_trends.audit_results.read_history
def scan(cwd):
    snapshot = original(cwd)
    Path('scanned').touch()
    deadline = time.monotonic() + 10
    while not Path('release').exists() and time.monotonic() < deadline:
        time.sleep(.025)
    assert Path('release').exists()
    return snapshot
run_trends.audit_results.read_history = scan
run_trends.reconcile(Path.cwd(), timeout=10)
""")
        self.wait_for(self.root / "scanned")
        self.audit(_record(2, command="optimize"))
        second = self.child("""
from pathlib import Path
from dynamix import run_trends
original = run_trends._lock_file
def acquire(handle):
    try:
        original(handle)
    except OSError:
        Path('contended').touch()
        raise
run_trends._lock_file = acquire
run_trends.reconcile(Path.cwd(), timeout=10)
""")
        try:
            self.wait_for(self.root / "contended")
        finally:
            (self.root / "release").touch()
        self.assertEqual(first.wait(timeout=15), 0)
        self.assertEqual(second.wait(timeout=15), 0)
        self.assertEqual([row["attempt_id"] for row in self.rows()], [f"{n:032x}" for n in (1, 2)])

    def test_recover_after_a_process_dies_during_replacement(self):
        self.audit(_record(1))
        run_trends.reconcile(self.root)
        original = self.destination.read_bytes()
        self.audit(_record(2, status="failed"))
        child = self.child("""
import os
from pathlib import Path
from dynamix import atomic_output, run_trends
def die_before_replace(temporary, destination):
    os._exit(79)
atomic_output._replace = die_before_replace
run_trends.reconcile(Path.cwd())
""")
        self.assertEqual(child.wait(timeout=15), 79)
        self.assertEqual(self.destination.read_bytes(), original)
        run_trends.reconcile(self.root)
        rows = self.rows()
        self.assertEqual([row["status"] for row in rows], ["success", "failed"])
        run_trends.reconcile(self.root)
        self.assertEqual(self.rows(), rows)

    def test_reader_is_the_source_of_eligible_attempts(self):
        self.audit(_record(1))
        self.audit(_record(2, status="running", end=None, workload=None))
        history, unreadable = read_history(self.root)
        self.assertEqual(unreadable, 0)
        self.assertEqual(run_trends.reconcile(self.root), run_trends.eligible_attempts(history))

    def test_terminal_publication_uses_shared_gui_scope(self):
        local = _record(1, command="optimize")
        self.audit(local)
        local_path = self.root / "Output" / "Audits" / local["attempt_id"] / "audit.json"
        foreign = self.root / "another-cwd" / "Output" / "Audits" / local["attempt_id"] / "audit.json"
        run_trends.publish_for_attempt(foreign, "optimize", cwd=self.root)
        self.assertFalse(self.destination.exists())
        run_trends.publish_for_attempt(local_path, "optimize", cwd=self.root)
        self.assertEqual([row["attempt_id"] for row in self.rows()], [local["attempt_id"]])

    def test_audit_success_failure_and_owned_stop_write_rows_automatically(self):
        with patch.object(run_audit.constants, "REPO_ROOT", self.root), patch.object(run_audit, "_installation", return_value={}):
            with run_audit.audit_attempt("stat", {}, interrupt_exit=130):
                self.assertFalse(self.destination.exists())
            with self.assertRaisesRegex(ValueError, "synthetic input"):
                with run_audit.audit_attempt("stat", {}, interrupt_exit=130):
                    raise ValueError("synthetic input")
            interrupted = run_audit._begin("stat", {})
            self.assertIsNotNone(interrupted)
            for _ in range(2):
                run_audit.confirm_stop(self.stat, interrupted.path.parent.name, 1, -15)
        self.assertEqual([row["status"] for row in self.rows()], ["success", "failed", "stopped"])

    def test_trend_io_failure_does_not_change_success_or_exception(self):
        stderr = io.StringIO()
        failure = ValueError("draw-value-sentinel")
        with (
            patch.object(run_audit.constants, "REPO_ROOT", self.root),
            patch.object(run_audit, "_installation", return_value={}),
            patch.object(run_trends, "write_atomic_text", side_effect=OSError("private-path-sentinel")),
            redirect_stderr(stderr),
        ):
            with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as result:
                pass
            with self.assertRaises(ValueError) as caught:
                with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as error:
                    raise failure
        self.assertIs(caught.exception, failure)
        self.assertEqual(len(stderr.getvalue().splitlines()), 2)
        self.assertNotIn("sentinel", stderr.getvalue())
        self.assertEqual(json.loads(result.path.read_bytes())["status"], "success")
        self.assertEqual(json.loads(error.path.read_bytes())["status"], "failed")
        self.assertFalse(self.destination.exists())
        run_trends.reconcile(self.root)
        self.assertEqual([row["status"] for row in self.rows()], ["success", "failed"])

    def test_terminal_json_write_failure_does_not_publish_a_trend(self):
        stderr = io.StringIO()
        with (
            patch.object(run_audit.constants, "REPO_ROOT", self.root),
            patch.object(run_audit, "_installation", return_value={}),
            patch.object(run_trends, "publish_for_attempt") as publish,
            redirect_stderr(stderr),
        ):
            with run_audit.audit_attempt("stat", {}, interrupt_exit=130) as attempt:
                running = attempt.path.read_bytes()
                self.enterContext(patch.object(run_audit, "write_atomic_text", side_effect=OSError("private-path-sentinel")))
        publish.assert_not_called()
        self.assertEqual(json.loads(running)["status"], "running")
        self.assertEqual(attempt.path.read_bytes(), running)
        self.assertFalse(self.destination.exists())
        self.assertEqual(len(stderr.getvalue().splitlines()), 1)
        self.assertNotIn("sentinel", stderr.getvalue())

    def test_chart_reads_csv_and_filters_incomplete_or_unusable_points(self):
        self.audit(_record(1, workload=None))
        self.audit(_record(2, command="optimize", status="stopped", duration=0))
        self.audit(_record(3, status="failed", duration=None))
        run_trends.reconcile(self.root)
        with self.destination.open("a", encoding="utf-8") as stream:
            stream.write("private-path-sentinel,stat,success,2026-01-02T10:00:00+00:00,,5\n")
            stream.write(f"{4:032x},stat,success,2026-01-02T10:00:00+00:00,,-1\n")
            stream.write(f"{5:032x},stat,success,2026-01-02T10:00:00,,5\n")
        points = run_trends.chart_points(self.root)
        self.assertEqual([(point["status"], point["duration_seconds"]) for point in points],
                         [("success", 5.0), ("stopped", 0.0)])
        self.assertNotIn("sentinel", repr(points))


class SlowdownTests(unittest.TestCase):
    def test_threshold_uses_the_median_of_five_finished_comparable_runs(self):
        target = _record(20, start=30, end=35, duration=7, workload=110)
        history = [
            _record(n, start=n, end=n + 1, duration=seconds, workload=99)
            for n, seconds in enumerate((1, 2, 3, 4, 100), start=1)
        ]
        history.extend([
            _record(9, start=25, end=30), _record(10, start=26, end=33),
            _record(11, start=27, end=28, status="failed"), _record(12, start=28, end=29, workload=98),
            _record(13, command="optimize", start=28, end=29), _record(14, start=28, end=29, workload=None),
            _record(15, start=31, end=29),
        ])
        warning = run_trends.slowdown_warning(target, [*history, target])
        self.assertEqual(warning, run_trends.Slowdown(3, tuple(f"{n:032x}" for n in (5, 4, 3, 2, 1))))
        for seconds in (5.99, 6):
            self.assertIsNone(run_trends.slowdown_warning(dict(target, duration_seconds=seconds), history))
        # A four-run median of 2.5 seconds would trigger a warning for this target.
        self.assertIsNone(run_trends.slowdown_warning(target, history[:4]))

    def test_only_a_successful_target_can_warn(self):
        history = [_record(n, start=n, end=n + 1) for n in range(1, 6)]
        target = _record(20, start=10, end=11, duration=11)
        self.assertIsNotNone(run_trends.slowdown_warning(target, history))
        for status in ("failed", "stopped"):
            with self.subTest(status=status):
                self.assertIsNone(run_trends.slowdown_warning(dict(target, status=status), history))

    def test_stat_resume_and_selected_families_independently_affect_comparability(self):
        history = [_record(n, start=n, end=n + 1) for n in range(1, 6)]
        target = _record(20, start=10, end=11, duration=11)
        self.assertIsNotNone(run_trends.slowdown_warning(target, history))
        resumed = dict(target, arguments=dict(target["arguments"], resume=True))
        self.assertIsNone(run_trends.slowdown_warning(resumed, history))
        different_family = dict(target, selected_families=["Naive", "LSTM"])
        self.assertIsNone(run_trends.slowdown_warning(different_family, history))

    def test_optimizer_strategies_affect_comparability(self):
        settings = dict(
            arguments={"resume": False, "validation": "walk-forward"},
            observed_families=["Naive"],
            strategies=["A"],
        )
        history = [dict(_record(n, command="optimize", start=n, end=n + 1), **settings) for n in range(1, 6)]
        target = dict(_record(20, command="optimize", start=10, end=11, duration=11), **settings)
        self.assertIsNotNone(run_trends.slowdown_warning(target, history))
        self.assertIsNone(run_trends.slowdown_warning(dict(target, strategies=["B"]), history))

    def test_one_new_draw_retains_comparability_and_ties_use_attempt_id(self):
        history = [_record(n, start=2, end=3, workload=100) for n in range(1, 7)]
        target = _record(20, start=4, end=5, duration=11, workload=101)
        warning = run_trends.slowdown_warning(target, history)
        self.assertEqual(warning, run_trends.Slowdown(5, tuple(f"{n:032x}" for n in (6, 5, 4, 3, 2))))
