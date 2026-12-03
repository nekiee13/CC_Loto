"""Reconcile frozen pre-audit paths with owner-added vendor clones."""

from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys


REPO = Path(__file__).resolve().parents[3]
BASELINE = REPO / "docs" / "audit" / "working" / "baseline.md"
EXPECTED_VENDOR = {"vendor/diagram-design/", "vendor/pele/"}
problems: list[str] = []
original: dict[str, tuple[str, str]] = {}
for line in BASELINE.read_text(encoding="utf-8").splitlines():
    match = re.fullmatch(r"\| ( M| D|\?\?) \| (.*?) \| (.*?) \|", line)
    if match:
        status, path, digest = match.groups()
        original[path] = (status, digest)

for relative, (_, expected) in original.items():
    path = REPO / relative
    if expected == "(absent)":
        if path.exists():
            problems.append(f"baseline deletion now present: {relative}")
    elif not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
        problems.append(f"baseline hash mismatch: {relative}")

result = subprocess.run(["git", "status", "--short", "--untracked-files=all"], cwd=REPO,
                        capture_output=True, text=True, check=False)
if result.returncode:
    problems.append(f"git status exit {result.returncode}")
live = {line[3:].replace("\\", "/"): line[:2] for line in result.stdout.splitlines()
        if not line[3:].replace("\\", "/").startswith("docs/audit/")}
if set(live) - set(original) != EXPECTED_VENDOR:
    problems.append(f"unexpected added outside-audit paths: {sorted(set(live) - set(original))}")
if set(original) - set(live):
    problems.append(f"missing pre-audit status paths: {sorted(set(original) - set(live))}")
for relative, (status, _) in original.items():
    if live.get(relative) != status:
        problems.append(f"status changed: {relative}: {status} -> {live.get(relative)}")

commits: dict[str, str] = {}
for directory in sorted(EXPECTED_VENDOR):
    path = REPO / directory
    head = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=False)
    dirty = subprocess.run(["git", "-C", str(path), "status", "--porcelain"],
                           capture_output=True, text=True, check=False)
    if head.returncode or dirty.returncode or dirty.stdout.strip():
        problems.append(f"vendor clone unavailable or dirty: {directory}")
    commits[directory] = head.stdout.strip()

print(f"frozen_paths={len(original)} live_outside_audit={len(live)} "
      f"owner_added_vendor={len(EXPECTED_VENDOR)} problems={len(problems)}")
for directory, head in commits.items():
    print(f"{directory} HEAD={head}")
for problem in problems:
    print(problem)
sys.exit(bool(problems))
