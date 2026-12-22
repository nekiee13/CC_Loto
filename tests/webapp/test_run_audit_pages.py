import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dynamix.webapp import audit_results, runner


APP = Path(__file__).resolve().parents[2] / "src" / "dynamix" / "webapp" / "app.py"
EARLY = "2026-01-02T10:00:00+00:00"
LATE = "2026-01-02T11:00:00+00:00"


class AuditFixtures(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stat_root = self.root / "BacktestOutput"
        self.opt_root = self.root / "Output"
        self.enterContext(patch.dict(os.environ, {
            "DYNAMIX_OUTPUT_DIR": str(self.stat_root),
            "DYNAMIX_DATA_FILE": str(self.root / "synthetic-missing.csv"),
            "DYNAMIX_MODEL_CACHE_DIR": str(self.root / "cache"),
        }))

    def write_attempt(self, number, command, status, started=EARLY, **evidence):
        attempt_id = f"{number:032x}"
        root = self.stat_root if command == "stat" else self.opt_root
        folder = root / "Audits" / attempt_id
        folder.mkdir(parents=True, exist_ok=True)
        record = dict(schema_version=1, attempt_id=attempt_id, command=command, status=status,
                      started_utc=started, **evidence)
        (folder / "audit.json").write_text(json.dumps(record), encoding="utf-8")
        return attempt_id

    def write_bad_attempt(self):
        path = self.stat_root / "Audits" / ("f" * 32) / "audit.json"
        path.parent.mkdir(parents=True)
        path.write_text("{malformed-secret-sentinel", encoding="utf-8")


class AuditHistoryTests(AuditFixtures):
    def test_latest_uses_start_then_id_and_skips_malformed(self):
        self.write_attempt(8, "stat", "success", ended_utc="2026-01-02T12:00:00+00:00")
        self.write_attempt(1, "stat", "failed", LATE)
        newest = self.write_attempt(2, "stat", "running", LATE)
        optimizer = self.write_attempt(3, "optimize", "stopped")
        self.write_bad_attempt()
        history, unreadable = audit_results.read_history(self.root)
        self.assertEqual(len(history), 4)
        self.assertEqual(unreadable, 1)
        latest = audit_results.latest_attempts(history)
        self.assertEqual(latest["stat"]["attempt_id"], newest)
        self.assertEqual(latest["optimize"]["attempt_id"], optimizer)

    def test_same_root_is_scanned_once_and_foreign_optimizer_is_hidden(self):
        self.stat_root = self.opt_root
        with patch.dict(os.environ, {"DYNAMIX_OUTPUT_DIR": str(self.opt_root)}):
            self.write_attempt(1, "stat", "success")
            self.write_attempt(2, "optimize", "stopped")
            self.write_bad_attempt()
            foreign = self.root / "different-working-directory"
            self.opt_root = foreign / "Output"
            self.write_attempt(3, "optimize", "success", LATE)
            history, unreadable = audit_results.read_history(self.root)
        self.assertEqual({record["attempt_id"] for record in history}, {f"{n:032x}" for n in (1, 2)})
        self.assertEqual(unreadable, 1)

    def test_download_strips_unsafe_and_unrecognized_fields(self):
        self.write_attempt(
            1, "stat", "failed", duration_seconds=float("nan"), warning_count=0,
            draw_input={"path": "C:/private-sentinel/input.csv", "sha256": "1" * 64,
                        "rows": 120, "columns": 7, "row": "draw-value-sentinel"},
            arguments={"workers": 2, "resume": "secret-sentinel"},
            environment={"python": "3.12.16", "os": "win32", "git_sha": "2" * 40, "home": "private-sentinel"},
            failure={"category": "input_load", "stage": "load_input", "exception_type": "ValueError",
                     "message": "secret-sentinel"},
            stages={"load_input": 1.0, "secret-sentinel": 9},
            log="secret-sentinel", selected_families=["Naive", "secret-sentinel"],
        )
        records, unreadable = audit_results.read_history(self.root)
        self.assertEqual(unreadable, 0)
        record, = records
        data = audit_results.download_bytes(record)
        self.assertNotIn(b"sentinel", data)
        downloaded = json.loads(data)
        self.assertEqual(downloaded["warning_count"], 0)
        self.assertIsNone(downloaded["duration_seconds"])
        self.assertEqual(downloaded["draw_input"], dict(path=None, sha256="1" * 64, rows=120, columns=7))
        self.assertEqual(downloaded["selected_families"], ["Naive"])
        self.assertEqual(downloaded["failure"]["exception_type"], "ValueError")
        self.assertEqual(downloaded["stages"], {"load_input": 1.0})


class AuditPageTests(AuditFixtures):
    def setUp(self):
        super().setUp()
        try:
            from streamlit.testing.v1 import AppTest
        except ModuleNotFoundError as exc:
            if exc.name == "streamlit":
                self.skipTest("Streamlit GUI extra absent")
            raise
        self.AppTest = AppTest
        self.enterContext(patch.object(runner, "_repo_root", return_value=self.root))
        self.launch = self.enterContext(patch.object(runner, "start_job", side_effect=AssertionError("audit view launched a job")))

    def render(self, page):
        from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage

        storage = MemoryMediaFileStorage("/mock/audit")
        with patch("streamlit.testing.v1.app_test.MemoryMediaFileStorage", return_value=storage):
            app = self.AppTest.from_file(str(APP), default_timeout=60).run()
            if page != "Home":
                app.sidebar.radio[0].set_value(page).run()
            self.assertFalse(app.exception, f"{page} raised: {app.exception}")
            self.assertEqual(app.header[0].value, page)
            downloads = {}
            for button in app.get("download_button"):
                url = button.proto.url
                raw = storage.get_file(url.rsplit("/", 1)[1]).content
                self.assertNotIn(b"sentinel", raw)
                record = json.loads(raw)
                downloads[record["command"]] = record
        self.launch.assert_not_called()
        return app, downloads

    def test_both_pages_show_and_download_success_and_failure(self):
        backtest = self.write_attempt(1, "stat", "success", duration_seconds=2.25, warning_count=0,
                                      observed_families=["Naive"], draw_input={"path": "synthetic.csv"})
        optimize = self.write_attempt(2, "optimize", "failed", LATE, duration_seconds=1.5, warning_count=2,
                                      observed_families=["PCE"], failure={"category": "exception", "message": "secret-sentinel"})
        for page in ("Home", "Reports"):
            with self.subTest(page=page):
                app, downloads = self.render(page)
                self.assertEqual([downloads[key]["attempt_id"] for key in ("stat", "optimize")], [backtest, optimize])
                self.assertEqual(downloads["stat"]["draw_input"]["path"], "synthetic.csv")
                self.assertTrue({"Succeeded", "Failed"}.issubset({element.value for element in app.markdown}))
                self.assertTrue({"Observed families · Naive", "Observed families · PCE"}.issubset({item.value for item in app.caption}))
                self.assertEqual([item.value for item in app.metric if item.label == "Runtime"], ["2.25 s", "1.50 s"])
                self.assertEqual([item.value for item in app.metric if item.label == "Warnings"], ["0", "2"])
                if page == "Reports":
                    self.assertTrue(any("another working directory" in item.value for item in app.caption))

    def test_both_pages_handle_missing_malformed_stopped_and_incomplete(self):
        for page in ("Home", "Reports"):
            with self.subTest(page=page, fixtures="absent"):
                app, downloads = self.render(page)
                self.assertEqual(downloads, {})
                self.assertIn("No run audits available.", [entry.value for entry in app.info])

        self.write_bad_attempt()
        self.write_attempt(1, "stat", "success", ended_utc="2026-01-02T12:00:00+00:00")
        running = self.write_attempt(2, "stat", "running", LATE)
        stopped = self.write_attempt(3, "optimize", "stopped", duration_seconds=3.0)
        for page in ("Home", "Reports"):
            with self.subTest(page=page, fixtures="mixed"):
                app, downloads = self.render(page)
                self.assertEqual([downloads[key]["attempt_id"] for key in ("stat", "optimize")], [running, stopped])
                statuses = {element.value for element in app.markdown}
                self.assertTrue({"Did not finish or is still running", "Stopped"}.issubset(statuses))
                self.assertIn("Some audit records could not be read.", [entry.value for entry in app.warning])
                self.assertNotIn("sentinel", repr([entry.value for entry in app.warning]))
                self.assertEqual([item.value for item in app.metric if item.label == "Warnings"], ["Unavailable", "Unavailable"])

    def test_both_pages_ignore_audits_without_a_matching_attempt_id(self):
        readable = self.write_attempt(1, "stat", "success")
        missing = self.write_attempt(2, "stat", "failed", LATE)
        mismatched = self.write_attempt(3, "optimize", "stopped", LATE)
        for root, attempt_id, replacement in ((self.stat_root, missing, None),
                                               (self.opt_root, mismatched, "f" * 32)):
            path = root / "Audits" / attempt_id / "audit.json"
            damaged = json.loads(path.read_text(encoding="utf-8"))
            if replacement is None:
                del damaged["attempt_id"]
            else:
                damaged["attempt_id"] = replacement
            path.write_text(json.dumps(damaged), encoding="utf-8")

        history, unreadable = audit_results.read_history(self.root)
        self.assertEqual(unreadable, 2)
        self.assertEqual([record["attempt_id"] for record in history], [readable])
        for page in ("Home", "Reports"):
            with self.subTest(page=page):
                app, downloads = self.render(page)
                self.assertEqual(set(downloads), {"stat"})
                self.assertEqual(downloads["stat"]["attempt_id"], readable)
                self.assertIn("Some audit records could not be read.", [entry.value for entry in app.warning])
