"""Compare DOT nodes and import sites exactly with E3 CSVs and current files."""

import csv
import re
from collections import Counter
from pathlib import Path


AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
with (AUDIT / "evidence/module_graph_nodes.csv").open(encoding="utf-8", newline="") as handle:
    expected_nodes = {row["module"]: row for row in csv.DictReader(handle)}
with (AUDIT / "evidence/module_edges.csv").open(encoding="utf-8", newline="") as handle:
    expected_edges = Counter(
        (row["source_module"], row["target_module"], row["line"])
        for row in csv.DictReader(handle) if row["target_module"]
    )

node_re = re.compile(r'^  "([^"]+)" \[component="([^"]+)", lines="(\d+)", path="([^"]+)"\];$')
edge_re = re.compile(r'^  "([^"]+)" -> "([^"]+)" \[line="(\d+)"\];$')
actual_nodes = {}
actual_edges = Counter()
for line in (AUDIT / "evidence/module_graph.dot").read_text(encoding="utf-8").splitlines():
    node = node_re.fullmatch(line)
    edge = edge_re.fullmatch(line)
    if node:
        module, component, lines, path = node.groups()
        actual_nodes[module] = (component, int(lines), path)
    elif edge:
        actual_edges[edge.groups()] += 1

errors = []
if set(actual_nodes) != set(expected_nodes):
    errors.append("node IDs differ")
for module, (component, lines, path) in actual_nodes.items():
    row = expected_nodes.get(module)
    if row and (component != row["component"] or path != row["file"]):
        errors.append(f"node attributes differ: {module}")
    target = ROOT / path
    if not target.is_file() or len(target.read_text(encoding="utf-8").splitlines()) != lines:
        errors.append(f"line count differs: {module}")
if actual_edges != expected_edges:
    errors.append("edge import sites differ")

print(f"dot_nodes={len(actual_nodes)} csv_nodes={len(expected_nodes)} dot_import_sites={sum(actual_edges.values())} csv_import_sites={sum(expected_edges.values())} errors={len(errors)}")
for error in errors:
    print(error)
raise SystemExit(1 if errors else 0)
