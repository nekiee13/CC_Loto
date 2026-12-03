"""Structural/content checks for the ten E8 diagram files; not a Mermaid renderer."""

import csv
import re
from pathlib import Path


AUDIT = Path(__file__).resolve().parents[1]
problems = []
total_mermaid = 0
for number in range(1, 11):
    name = f"D-{number:02d}"
    draft = AUDIT / "diagrams/drafts" / f"{name}.md"
    final = AUDIT / "diagrams" / f"{name}.md"
    if not draft.is_file() or not final.is_file():
        problems.append(f"{name} missing draft or content-review version")
        continue
    text = final.read_text(encoding="utf-8")
    blocks = re.findall(r"```mermaid\s*\n(.*?)```", text, re.S)
    total_mermaid += len(blocks)
    if name == "D-02" and blocks:
        problems.append("D-02 should remain a text tree")
    if name != "D-02" and not blocks:
        problems.append(f"{name} missing Mermaid block")
    if "Change from v" not in text:
        problems.append(f"{name} missing version change note")
    for index, block in enumerate(blocks, 1):
        first = block.strip().splitlines()[0]
        if first not in ("mindmap", "classDiagram", "sequenceDiagram", "flowchart LR"):
            problems.append(f"{name} block {index} unexpected type: {first}")
        if first.startswith("flowchart"):
            count = len(set(re.findall(r"\b([A-Za-z]\w*)\[[^\]]+\]", block)))
        elif first == "classDiagram":
            count = len(re.findall(r"^\s*class\s+\w+", block, re.M))
        elif first == "sequenceDiagram":
            count = len(re.findall(r"^\s*(?:actor|participant)\s+\w+", block, re.M))
        else:
            count = sum(bool(line.strip()) for line in block.splitlines()) - 1
        if count > 25:
            problems.append(f"{name} block {index} has {count} nodes/participants")
    print(f"{name} mermaid_blocks={len(blocks)}")

d06 = (AUDIT / "diagrams/D-06.md").read_text(encoding="utf-8")
for number in range(1, 8):
    if not re.search(rf"^### W{number:02d} —", d06, re.M):
        problems.append(f"D-06 missing W{number:02d}")
if len(re.findall(r"```mermaid", d06)) != 7:
    problems.append("D-06 does not have exactly seven workflow diagrams")

with (AUDIT / "evidence/evidence_register.csv").open(encoding="utf-8", newline="") as handle:
    findings = list(csv.DictReader(handle))
confirmed = {row["finding_id"] for row in findings if row["status"].startswith("Confirmed")}
candidates = {row["finding_id"] for row in findings if row["status"].startswith("Candidate")}
d10 = (AUDIT / "diagrams/D-10.md").read_text(encoding="utf-8")
diagram_block = re.findall(r"```mermaid\s*\n(.*?)```", d10, re.S)[0]
ids = set(re.findall(r"F-\d{3}", diagram_block))
counts = [int(value) for value in re.findall(r"(\d+) confirmed", diagram_block)]
if ids != confirmed | candidates or sum(counts) != len(confirmed):
    problems.append(f"D-10 mismatch: diagram={sorted(ids)}, confirmed={sorted(confirmed)}, candidates={sorted(candidates)}, count_total={sum(counts)}")
print(f"mermaid_blocks={total_mermaid} confirmed={len(confirmed)} candidates={len(candidates)} problems={len(problems)}")
for problem in problems:
    print(problem)
raise SystemExit(1 if problems else 0)
