"""Check D-03/D-07/D-09 nodes against audit inventory and source references."""

import csv
import re
from pathlib import Path


AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
with (AUDIT / "evidence/file_inventory.csv").open(encoding="utf-8", newline="") as handle:
    files = {row["path"] for row in csv.DictReader(handle)}
with (AUDIT / "evidence/diagram_node_inventory.csv").open(encoding="utf-8", newline="") as handle:
    rows = list(csv.DictReader(handle))

errors = []
for diagram in ("D-03", "D-07", "D-09"):
    content = (AUDIT / "diagrams" / f"{diagram}.md").read_text(encoding="utf-8")
    declared = dict(re.findall(r"\b([A-Za-z]\w*)\[([^\]]+)\]", content))
    mapped = {row["node"]: row for row in rows if row["diagram"] == diagram}
    if set(declared) != set(mapped):
        errors.append(f"{diagram} declared/mapped difference: {sorted(set(declared) ^ set(mapped))}")
    for node, label in declared.items():
        row = mapped.get(node)
        if row is None:
            continue
        if label != row["label"]:
            errors.append(f"{diagram} {node} label mismatch")
        if row["inventory_path"] not in files:
            errors.append(f"{diagram} {node} source absent from file inventory")
        source = re.fullmatch(r"([^:]+):(\d+)(?:-(\d+))? @ B-20261115-1345", row["source_ref"])
        if source is None:
            errors.append(f"{diagram} {node} malformed source reference")
        else:
            path, first, last = source.groups()
            target = ROOT / path
            if not target.is_file():
                errors.append(f"{diagram} {node} source missing")
            elif int(last or first) > len(target.read_text(encoding="utf-8").splitlines()):
                errors.append(f"{diagram} {node} source line beyond file")
    print(f"{diagram} declared={len(declared)} mapped={len(mapped)}")

print(f"node_inventory_rows={len(rows)} errors={len(errors)}")
for error in errors:
    print(error)
raise SystemExit(1 if errors else 0)
