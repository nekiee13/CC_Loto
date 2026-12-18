# -----------------------
# run_tests.py
# -----------------------
"""
Layered unittest runner for the DynaMix project.

Supports repo layout:
  repo_root/
    run_tests.py
    src/
      dynamix/...
    tests/
      core_unit/
      contract/
      optimization/
      state_integrity/
      integration/
      optional/

Key behaviors:
- Adds repo_root and repo_root/src to sys.path so tests can import:
    - entrypoints in repo root (if any)
    - package modules under src/dynamix
- Layer selection:
    --layer all (default) runs DEFAULT_LAYERS, optional only if --include-optional
    --layer <one layer> runs that layer; if --include-optional and not optional, also runs optional
- Pattern selection:
    --pattern test*.py (default)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import unittest
from pathlib import Path
from typing import Iterable, List


# ----------------------------------------------------------------------
# Layer configuration
# ----------------------------------------------------------------------
LAYER_DIRS = {
    "core-unit": "tests/core_unit",
    "contract": "tests/contract",
    "optimization-core": "tests/optimization",
    "state-integrity": "tests/state_integrity",
    "integration": "tests/integration",
    "webapp": "tests/webapp",
    "optional": "tests/optional",
}

DEFAULT_LAYERS = ["core-unit", "contract", "optimization-core", "state-integrity", "integration", "webapp"]
DEFAULT_PATTERN = "test*.py"


# ----------------------------------------------------------------------
# Discovery helpers
# ----------------------------------------------------------------------
def _discover(start_dir: str, pattern: str, *, top_level_dir: str) -> unittest.TestSuite:
    """
    Use unittest discovery with an explicit top-level directory.
    This makes imports stable when tests are a package (tests/__init__.py present)
    and when code lives under src/.
    """
    loader = unittest.TestLoader()
    return loader.discover(start_dir=start_dir, pattern=pattern, top_level_dir=top_level_dir)


def _suite_for_layers(layers: Iterable[str], pattern: str, *, repo_root: Path) -> unittest.TestSuite:
    suite = unittest.TestSuite()
    for layer in layers:
        rel = LAYER_DIRS.get(layer)
        if not rel:
            continue
        start_dir = repo_root / rel
        if not start_dir.exists():
            continue
        suite.addTests(_discover(str(start_dir), pattern, top_level_dir=str(repo_root)))
    return suite


def _resolve_layers(requested_layer: str, include_optional: bool) -> List[str]:
    if requested_layer == "all":
        layers = list(DEFAULT_LAYERS)
        if include_optional:
            layers.append("optional")
        return layers

    # Single layer
    layers = [requested_layer]
    if requested_layer != "optional" and include_optional:
        layers.append("optional")
    return layers


class _ReportedResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = []
        self.passed = []

    def startTest(self, test):
        self.started.append(test.id())
        super().startTest(test)

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def _run_reported(layers, args, repo_root):
    """Run the selected layers and record actual results for each layer."""
    suites = {layer: _suite_for_layers([layer], args.pattern, repo_root=repo_root) for layer in layers}
    report = {"python": sys.version, "platform": sys.platform, "pattern": args.pattern, "layers": {}}
    runner = unittest.TextTestRunner(verbosity=args.verbosity, failfast=args.failfast,
                                     resultclass=_ReportedResult)
    successful = True
    for layer, suite in suites.items():
        print(f"Layer {layer}", file=runner.stream)
        discovered = suite.countTestCases()
        start = time.monotonic()
        result = runner.run(suite)
        skip_reasons = {}
        for test, reason in result.skipped:
            # unittest reports skipped subtests separately, but counts their parent once.
            parent = getattr(test, "test_case", test)
            skip_reasons.setdefault(parent.id(), []).append(reason)
        report["layers"][layer] = {
            "discovered": discovered,
            "ran": result.testsRun,
            "duration_seconds": round(time.monotonic() - start, 3),
            "started": result.started,
            "passed": result.passed,
            "skips": {test_id: " | ".join(reasons) for test_id, reasons in skip_reasons.items()},
            "failures": [test.id() for test, _ in result.failures],
            "errors": [test.id() for test, _ in result.errors],
            "expected_failures": [test.id() for test, _ in result.expectedFailures],
            "unexpected_successes": [test.id() for test in result.unexpectedSuccesses],
        }
        successful &= result.wasSuccessful()
        if args.failfast and not successful:
            break
    args.ci_results.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if successful else 1


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Layered unittest runner (DynaMix QA).")
    parser.add_argument(
        "--layer",
        default="all",
        choices=["all", *LAYER_DIRS.keys()],
        help="QA layer to run. 'all' runs default layers; optional included only with --include-optional.",
    )
    parser.add_argument(
        "--include-optional",
        action="store_true",
        help="Include optional-dependency tests (tests/optional).",
    )
    parser.add_argument(
        "--pattern",
        default=DEFAULT_PATTERN,
        help=f"Discovery pattern (default: {DEFAULT_PATTERN}).",
    )
    parser.add_argument(
        "--failfast",
        action="store_true",
        help="Stop on first failure.",
    )
    parser.add_argument(
        "--verbosity",
        type=int,
        default=2,
        help="unittest verbosity (default: 2).",
    )
    parser.add_argument("--ci-results", type=Path, help="Record per-layer test outcomes and durations as JSON.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    src_dir = repo_root / "src"

    # Ensure repo imports (root entrypoints) and package imports (src/dynamix) both work.
    sys.path.insert(0, str(repo_root))
    if src_dir.exists():
        sys.path.insert(0, str(src_dir))

    layers = _resolve_layers(args.layer, args.include_optional)
    if args.ci_results is not None:
        return _run_reported(layers, args, repo_root)

    suite = _suite_for_layers(layers, args.pattern, repo_root=repo_root)
    runner = unittest.TextTestRunner(verbosity=args.verbosity, failfast=args.failfast)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
