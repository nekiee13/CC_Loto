"""Validate DATA.csv from the tested Git commit without logging draw data."""

import contextlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time


def validation_failure(exc: Exception) -> str:
    # Only emit locations from the loader's fixed diagnostic prefixes. A
    # rejected cell or an unexpected column name can contain arbitrary text.
    message = str(exc)
    pair = re.fullmatch(r"Invalid draw order at processed row position (\d+): expected (TS_[1-7]) < (TS_[1-7])\.", message)
    if pair:
        return f"draw order, processed row position {pair[1]}, columns {pair[2]} and {pair[3]}"
    order = re.fullmatch(r"Out-of-order date at input row position ([0-9]+)\.", message)
    if order:
        return f"out-of-order date, input row position {order[1]}"
    truth = re.match(
        r"Invalid TS truth: \d+ value\(s\) in column '(TS_[1-7])'; first at processed row position (\d+),",
        message,
    )
    if truth:
        return f"historical domain, column {truth[1]}, processed row position {truth[2]}"
    cell = re.match(
        r"Invalid TS input: \d+ cell\(s\) in \d+ row\(s\), including \d+ all-invalid row\(s\); "
        r"first at processed row position (\d+), column '(TS_[1-7])'\.",
        message,
    )
    if cell:
        return f"invalid number, column {cell[2]}, processed row position {cell[1]}"
    return "invalid schema, date, history length or unreadable input"


def check(commit: str) -> int:
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        print("Committed input unavailable: expected a full commit SHA.")
        return 2
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="dynamix-input-ci-") as work:
        root = Path(work)
        path = root / "input.csv"
        with path.open("wb") as stream:
            result = subprocess.run(
                ["git", "-c", f"safe.directory={Path.cwd().as_posix()}", "cat-file", "blob", f"{commit}:DATA.csv"],
                stdout=stream, stderr=subprocess.DEVNULL,
            )
        if result.returncode:
            print("Committed input unavailable: DATA.csv blob missing.")
            return 2
        os.environ.update(DYNAMIX_OUTPUT_DIR=str(root / "output"),
                          DYNAMIX_MODEL_CACHE_DIR=str(root / "cache"))
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            from dynamix.data_utils import load_lottery_data

            try:
                load_lottery_data(csv_path=path)
            except Exception as exc:
                failure = validation_failure(exc)
            else:
                failure = None
    if failure:
        print(f"Committed DATA.csv failed validation: {failure}.")
        return 1
    print(f"Committed DATA.csv passed for {commit} ({time.perf_counter() - start:.3f}s).")
    return 0


if __name__ == "__main__":
    sys.exit(check(sys.argv[1] if len(sys.argv) == 2 else ""))
