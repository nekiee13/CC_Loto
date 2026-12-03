"""Read-only comparison of E0 pre-audit paths to their frozen worktree hashes."""

from __future__ import annotations

import hashlib
import pathlib
import re
import subprocess
import sys


ROOT = pathlib.Path(__file__).resolve().parents[3]
BASELINE = pathlib.Path(__file__).with_name("baseline.md")
rows: list[tuple[str, pathlib.Path, str]] = []
for line in BASELINE.read_text(encoding="utf-8").splitlines():
    match = re.fullmatch(r"\| ( M| D|\?\?) \| (.*?) \| (.*?) \|", line)
    if match:
        status, relative, expected = match.groups()
        rows.append((status, ROOT / relative, expected))

problems: list[str] = []
for status, path, expected in rows:
    if expected == "(absent)":
        if path.exists():
            problems.append(f"unexpectedly present: {path.relative_to(ROOT)}")
    elif not path.is_file():
        problems.append(f"missing: {path.relative_to(ROOT)}")
    elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        problems.append(f"hash mismatch: {path.relative_to(ROOT)}")

git_status = subprocess.run(
    ["git", "status", "--short", "--untracked-files=all"],
    cwd=ROOT, text=True, capture_output=True, check=False
)
outside = [
    row for row in git_status.stdout.splitlines()
    if not row[3:].replace("\\", "/").startswith("docs/audit/")
]
if git_status.returncode:
    problems.append(f"git status exit {git_status.returncode}")
if len(outside) != len(rows):
    problems.append(f"outside status count {len(outside)} != baseline {len(rows)}")

print(f"baseline_rows={len(rows)} outside_status_rows={len(outside)} mismatches={len(problems)}")
for problem in problems:
    print(problem)
sys.exit(1 if problems else 0)
