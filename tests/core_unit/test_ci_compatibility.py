"""Compatibility evidence must prove all defaults and native witnesses."""

from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import run_tests
from tools.ci.verify_test_results import BASELINE, POSIX_WITNESS, WINDOWS_WITNESSES, verify


_REQUIRED = {
    f"{cls}.{method}"
    for cls, methods in WINDOWS_WITNESSES.items()
    for method in methods
}
_TREE = "tests.webapp.test_windows_runner.TestWindowsJobTree.test_delayed_descendant"


def _report(platform="win32"):
    layers = {}
    required = _REQUIRED if platform == "win32" else {POSIX_WITNESS}
    for layer, minimum in BASELINE.items():
        ids = sorted(test for test in required if test.startswith(f"tests.{layer.replace('-', '_')}."))
        ids.extend(f"{layer}.fixture.{i}" for i in range(minimum - len(ids)))
        layers[layer] = {
            "discovered": minimum,
            "ran": minimum,
            "started": list(ids),
            "passed": list(ids),
            "skips": {},
            "errors": [],
            "failures": [],
            "unexpected_successes": [],
        }
    return {"python": "3.12.14", "platform": platform, "pattern": "test*.py", "layers": layers}


class TestCompatibilityEvidence(unittest.TestCase):
    def test_requires_windows_native_witness_to_pass(self):
        baseline = _report()
        self.assertEqual(verify(baseline, "windows", "3.12"), [])
        layer = baseline["layers"]["webapp"]
        layer["skips"][_TREE] = "injected platform guard"
        self.assertIn("webapp must report one passing or skipped result per test.", verify(baseline, "windows", "3.12"))
        layer["passed"].remove(_TREE)
        self.assertIn("Required witness did not pass: " + _TREE, verify(baseline, "windows", "3.12"))
        del layer["skips"][_TREE]
        layer["started"].remove(_TREE)
        layer["discovered"] -= 1
        layer["ran"] -= 1
        self.assertIn("Required witness did not pass: " + _TREE, verify(baseline, "windows", "3.12"))

    def test_rejects_reduced_aggregate_and_wrong_interpreter(self):
        baseline = _report()
        self.assertIn("Expected Python 3.13, got 3.12.", verify(baseline, "windows", "3.13"))
        del baseline["layers"]["core-unit"]
        self.assertIn("All six default layers must run in order.", verify(baseline, "windows", "3.12"))

    def test_requires_full_discovery_and_minimum_layer_size(self):
        self.assertEqual(tuple(BASELINE.values()), (111, 166, 36, 17, 70, 114))
        baseline = _report()
        layer = baseline["layers"]["core-unit"]
        minimum = BASELINE["core-unit"]
        layer["discovered"] += 1
        self.assertIn(f"core-unit ran {minimum} of {minimum + 1} tests, minimum {minimum}.",
                      verify(baseline, "windows", "3.12"))

        layer["started"].pop()
        layer["passed"].pop()
        layer["ran"] = layer["discovered"] = minimum - 1
        self.assertIn(f"core-unit ran {minimum - 1} of {minimum - 1} tests, minimum {minimum}.",
                      verify(baseline, "windows", "3.12"))

    def test_rejects_each_unsuccessful_outcome(self):
        for field in ("failures", "errors", "unexpected_successes"):
            with self.subTest(field=field):
                baseline = _report()
                layer = baseline["layers"]["core-unit"]
                layer[field] = [layer["passed"].pop()]
                self.assertIn("core-unit contains failures or errors.", verify(baseline, "windows", "3.12"))

    def test_requires_the_matching_platform(self):
        windows = _report()
        linux = _report("linux")
        self.assertEqual(verify(linux, "linux", "3.12"), [])
        self.assertIn("Expected linux, got win32.", verify(windows, "linux", "3.12"))
        self.assertIn("Expected win32, got linux.", verify(linux, "windows", "3.12"))


class TestCompatibilityReporter(unittest.TestCase):
    def test_subtest_skips_count_once_and_do_not_hide_a_failure(self):
        class Cases(unittest.TestCase):
            def test_partial(self):
                with self.subTest(case="available"):
                    pass
                for reason in ("runtime unavailable", "feature unavailable"):
                    with self.subTest(reason=reason):
                        self.skipTest(reason)

            def test_failing(self):
                self.test_partial()
                with self.subTest(case="failure"):
                    self.fail("synthetic subtest failure")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            args = SimpleNamespace(pattern="test*.py", ci_results=root / "results.json",
                                   verbosity=2, failfast=False)
            for name, code in (("test_partial", 0), ("test_failing", 1)):
                with self.subTest(case=name):
                    test = Cases(name)
                    with patch.object(run_tests, "_suite_for_layers", return_value=unittest.TestSuite([test])), \
                         redirect_stderr(StringIO()):
                        self.assertEqual(run_tests._run_reported(["core-unit"], args, root), code)
                    layer = json.loads(args.ci_results.read_text(encoding="utf-8"))["layers"]["core-unit"]
                    self.assertEqual((layer["discovered"], layer["ran"]), (1, 1))
                    self.assertEqual(layer["started"], [test.id()])
                    self.assertEqual(layer["passed"], [])
                    self.assertEqual(layer["skips"], {test.id(): "runtime unavailable | feature unavailable"})
                    self.assertEqual(layer["failures"], [test.id() + " (case='failure')"] if code else [])
                    aggregate = _report()
                    core = aggregate["layers"]["core-unit"]
                    core["started"][0] = test.id()
                    core["passed"].pop(0)
                    core.update(skips=layer["skips"], failures=layer["failures"])
                    expected = ["core-unit contains failures or errors."] if code else []
                    self.assertEqual(verify(aggregate, "windows", "3.12"), expected)

    def test_report_and_exit_reflect_actual_test_outcomes(self):
        def passes():
            pass

        def skips():
            raise unittest.SkipTest("synthetic optional dependency")

        def fails():
            raise AssertionError("synthetic test failure")

        def errors():
            raise RuntimeError("synthetic runtime error")

        cases = tuple(map(unittest.FunctionTestCase, (passes, skips, fails, errors)))
        with TemporaryDirectory() as directory:
            root = Path(directory)
            args = SimpleNamespace(pattern="test*.py", ci_results=root / "results.json",
                                   verbosity=2, failfast=False)
            for selected, code in ((cases, 1), (cases[:2], 0)):
                with self.subTest(exit_code=code):
                    with patch.object(run_tests, "_suite_for_layers", return_value=unittest.TestSuite(selected)), \
                         redirect_stderr(StringIO()):
                        self.assertEqual(run_tests._run_reported(["core-unit"], args, root), code)
                    report = json.loads(args.ci_results.read_text(encoding="utf-8"))["layers"]["core-unit"]
                    expected = {
                        "discovered": len(selected), "ran": len(selected),
                        "started": [item.id() for item in selected], "passed": [cases[0].id()],
                        "skips": {cases[1].id(): "synthetic optional dependency"},
                        "failures": [cases[2].id()] if code else [], "errors": [cases[3].id()] if code else [],
                    }
                    self.assertEqual({field: report[field] for field in expected}, expected)
