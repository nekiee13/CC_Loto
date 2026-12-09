"""Isolated Git identity and privacy controls for the hosted input validator."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
HEADER = "Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7\n"
ROW = "01/01/2026,1,2,3,4,5,1,2\n"
MARKER = "PRIVATE_U55_SENTINEL"


class CommittedDrawTests(unittest.TestCase):
    def test_exact_blob_and_sanitized_failures(self):
        with tempfile.TemporaryDirectory() as work:
            repo = Path(work)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                     "-c", "commit.gpgsign=false", *args], cwd=repo, stderr=subprocess.PIPE,
                ).decode().strip()

            git("init", "--quiet")
            git("commit", "--allow-empty", "-qm", "empty")
            missing = git("rev-parse", "HEAD")
            path = repo / "DATA.csv"
            fallback = repo / "fallback.csv"
            fallback.write_text(HEADER + ROW * 200, encoding="utf-8")

            def check(sha, code, diagnostic):
                env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), DYNAMIX_DATA_FILE=str(fallback))
                result = subprocess.run(
                    [sys.executable, "-B", str(ROOT / "tools/ci/validate_committed_draws.py"), sha],
                    cwd=repo, env=env, capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(result.returncode, code)
                self.assertIn(diagnostic, result.stdout)
                self.assertEqual(result.stderr, "")
                for private in (MARKER, "971332452817", "01/01/2026", "Traceback", "value="):
                    self.assertNotIn(private, result.stdout + result.stderr)

            for content, code, diagnostic in (
                (HEADER + ROW * 200, 0, "passed"),
                (HEADER + ROW.replace("01/01/2026", "02/01/2026") + ROW,
                 1, "out-of-order date, input row position 1"),
                (HEADER.replace("TS_1", MARKER) + ROW, 1, "invalid schema"),
                (HEADER + ROW.replace(",5,1,2", ",5,971332452817,2") + ROW.replace("01/01/2026", "02/01/2026"),
                 1, "column TS_6, processed row position 0"),
                (HEADER + ROW.replace(",5,1,2", f",5,{MARKER},2"), 1, "column TS_6"),
            ):
                with self.subTest(diagnostic=diagnostic):
                    path.write_text(content, encoding="utf-8")
                    git("add", "DATA.csv")
                    git("commit", "-qm", "synthetic input")
                    path.write_text("invalid working copy", encoding="utf-8")
                    check(git("rev-parse", "HEAD"), code, diagnostic)
            path.write_bytes(fallback.read_bytes())
            check(missing, 2, "blob missing")
