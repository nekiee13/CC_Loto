import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.ci import check_complexity


class ComplexityGateTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "pyproject.toml").write_text(
            '[tool.dynamix.complexity]\n'
            'ceiling = 25\n'
            '[tool.dynamix.complexity.caps."legacy.py"]\n'
            '"Worker.protected" = 49\n'
            'maintenance = 11\n',
            encoding="utf-8",
        )
        self.legacy = self.root / "legacy.py"
        self.legacy.write_text(
            "class Worker:\n"
            "    async def protected(self):\n"
            "        pass\n"
            "\n"
            "def maintenance():\n"
            "    pass\n",
            encoding="utf-8",
        )

    def diagnostic(self, path, name, line, score):
        return {
            "code": "C901",
            "filename": str(self.root / path),
            "location": {"row": line},
            "message": f"`{name}` is too complex ({score} > 0)",
        }

    def run_gate(self, *, above=49, below=11, extra=None, warning="", scan_exit=1):
        diagnostics = [self.diagnostic("legacy.py", "protected", 2, above)]
        if below is not None:
            diagnostics.append(self.diagnostic("legacy.py", "maintenance", 5, below))
        paths = b"legacy.py\0"
        if extra is not None:
            diagnostics.append(extra)
            extra_path = Path(extra["filename"])
            if extra_path != self.legacy:
                extra_path.write_text("def protected():\n    pass\n", encoding="utf-8")
                paths += extra_path.name.encode() + b"\0"

        git = ["git", "ls-files", "-z", "--", "*.py", "*.pyi"]
        ruff = [*check_complexity.RUFF_SCAN, *sorted(paths.decode().split("\0")[:-1])]

        def fake_run(command, **_kwargs):
            if command == git:
                return subprocess.CompletedProcess(command, 0, paths, b"")
            self.assertEqual(command, ruff)
            return subprocess.CompletedProcess(command, scan_exit, json.dumps(diagnostics), warning)

        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.object(check_complexity.subprocess, "run", side_effect=fake_run),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            result = check_complexity.main(self.root)
        return result, stdout.getvalue(), stderr.getvalue()

    def test_exact_caps_and_ceiling_pass(self):
        result, output, error = self.run_gate(extra=self.diagnostic("fresh.pyi", "new", 1, 25))
        self.assertEqual(result, 0, error)
        self.assertIn("2 tracked Python paths, 3 scores, ceiling 25", output)

    def test_new_function_in_legacy_file_exceeds_ceiling(self):
        result, _, error = self.run_gate(extra=self.diagnostic("legacy.py", "new", 8, 26))
        self.assertEqual(result, 1, error)
        self.assertIn("legacy.py:8: C901 new scored 26, ceiling 25", error)

    def test_same_name_in_another_path_uses_ceiling(self):
        result, _, error = self.run_gate(extra=self.diagnostic("fresh.py", "protected", 1, 26))
        self.assertEqual(result, 1, error)
        self.assertIn("fresh.py:1: C901 protected scored 26, ceiling 25", error)

    def test_protected_growth_above_and_below_ceiling_fails(self):
        for scores, message in (
            ({"above": 50}, "Worker.protected scored 50, recorded cap 49"),
            ({"below": 12}, "maintenance scored 12, recorded cap 11"),
        ):
            with self.subTest(scores=scores):
                result, _, error = self.run_gate(**scores)
                self.assertEqual(result, 1, error)
                self.assertIn(message, error)

    def test_protected_improvement_requires_lower_cap(self):
        result, _, error = self.run_gate(below=10)
        self.assertEqual(result, 1, error)
        self.assertIn("maintenance scored 10, recorded cap 11", error)
        self.assertIn("lower the cap to the measured score", error)

    def test_stale_and_ambiguous_inventory_fail(self):
        original = self.legacy.read_text(encoding="utf-8")
        for source, definitions in (
            (original.replace("def maintenance", "def renamed"), 0),
            (original + "\ndef maintenance():\n    pass\n", 2),
        ):
            with self.subTest(definitions=definitions):
                self.legacy.write_text(source, encoding="utf-8")
                result, _, error = self.run_gate()
                self.assertEqual(result, 2, error)
                self.assertIn(f"legacy.py::maintenance has {definitions} definitions", error)

    def test_missing_protected_score_fails(self):
        result, _, error = self.run_gate(below=None)
        self.assertEqual(result, 1, error)
        self.assertIn("missing Ruff score for maintenance", error)

    def test_ruff_warning_fails_even_with_exit_zero(self):
        result, _, error = self.run_gate(scan_exit=0, warning="warning: Failed to lint a source")
        self.assertEqual(result, 2, error)
        self.assertIn("Ruff scan failed (exit 0): warning: Failed to lint a source", error)

    def test_ruff_command_failure_fails_the_gate(self):
        result, _, error = self.run_gate(scan_exit=2)
        self.assertEqual(result, 2, error)
        self.assertIn("Ruff scan failed (exit 2)", error)
