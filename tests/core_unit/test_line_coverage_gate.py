import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


GATE = Path(__file__).resolve().parents[2] / "tools" / "ci" / "check_line_coverage.py"


class LineCoverageGateTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.report = Path(directory) / "coverage.json"

    def run_gate(self, totals=None):
        if totals is not None:
            self.report.write_text(json.dumps({"totals": totals}), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(GATE), str(self.report), "--fail-under", "62"],
            capture_output=True,
            text=True,
        )

    def test_exact_floor_passes_when_combined_coverage_is_lower(self):
        result = self.run_gate({"covered_lines": 62, "num_statements": 100, "percent_covered": 40})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("62/100 (62.00%)", result.stdout)

    def test_rounded_floor_fails_when_combined_coverage_is_higher(self):
        result = self.run_gate({"covered_lines": 619999, "num_statements": 1000000, "percent_covered": 90})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("(62.00%)", result.stdout)

    def test_invalid_statement_counts_fail(self):
        for covered, statements in [(0, 0), (True, 100), (62.0, 100)]:
            with self.subTest(covered=covered, statements=statements):
                result = self.run_gate({"covered_lines": covered, "num_statements": statements})
                self.assertEqual(result.returncode, 2, result.stdout)

    def test_missing_report_fails(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("Cannot read coverage totals", result.stderr)
