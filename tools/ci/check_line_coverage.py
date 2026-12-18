"""Enforce statement coverage using counts from a Coverage.py JSON report."""

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--fail-under", required=True, type=int, metavar="PERCENT")
    args = parser.parse_args()
    if not 0 <= args.fail_under <= 100:
        parser.error("--fail-under must be between 0 and 100")

    try:
        totals = json.loads(args.report.read_text(encoding="utf-8"))["totals"]
        covered = totals["covered_lines"]
        statements = totals["num_statements"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(f"Cannot read coverage totals from {args.report}: {error}")

    if type(covered) is not int or type(statements) is not int:
        parser.error("Coverage totals must contain integer covered-line and statement counts")
    if statements <= 0 or not 0 <= covered <= statements:
        parser.error("Coverage totals must contain valid covered-line and nonzero statement counts")

    percent = 100 * covered / statements
    print(f"Line coverage: {covered}/{statements} ({percent:.2f}%), minimum {args.fail_under}%")
    # Compare counts exactly so rounding cannot cause a below-floor result to pass.
    if 100 * covered < args.fail_under * statements:
        print("Line coverage is below the required minimum.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
