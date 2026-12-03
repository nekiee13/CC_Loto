"""Cross-check the six published audit documents against scoped inventories."""

from collections import Counter
import csv
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
read = lambda path: (ROOT / path).read_text(encoding="utf-8")
docs = {name: read(name) for name in [
    "README.md", "AS-IS.md", "Architectural_&_Functional_Analysis.md",
    "Software_requirement_specification.md", "Notes.md", "User_manual.md",
]}
problems: list[str] = []


def rows(path: str) -> list[dict[str, str]]:
    with (ROOT / path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


inventory = rows("evidence/file_inventory.csv")
modules = rows("evidence/module_graph_nodes.csv")
entrypoints = rows("evidence/entry_points.csv")
edge_rows = rows("evidence/module_edges.csv")
edges = [row for row in edge_rows if row["target_module"]]
findings = rows("evidence/evidence_register.csv")
if len(inventory) != 131:
    problems.append(f"inventory count {len(inventory)}")
if len(modules) != 110:
    problems.append(f"module count {len(modules)}")
if len(entrypoints) != 74:
    problems.append(f"entry count {len(entrypoints)}")
if len(edges) != 217:
    problems.append(f"import count {len(edges)}")
if len(edge_rows) - len(edges) != 41:
    problems.append(f"zero-outgoing marker count {len(edge_rows) - len(edges)}")
for word, document in [("131", "AS-IS.md"), ("110", "AS-IS.md"),
                       ("217", "AS-IS.md"), ("74", "AS-IS.md"),
                       ("131", "README.md"), ("110", "README.md"),
                       ("74", "README.md")]:
    if not re.search(rf"\b{word}\b", docs[document]):
        problems.append(f"{document} missing expected {word}")

states = Counter(row["status"].split(" ")[0] for row in findings)
if states["Confirmed"] != 9 or states["Candidate"] != 2:
    problems.append(f"finding statuses {states}")
notes_ids = set(re.findall(r"\|\s*(F-\d{3})\s*\|", docs["Notes.md"]))
if notes_ids != {row["finding_id"] for row in findings}:
    problems.append(f"Notes finding IDs differ from register: {notes_ids}")
confirmed_lines = [line for line in docs["Notes.md"].splitlines()
                   if re.match(r"\|\s*\d+\s*\|\s*F-\d{3}\s*\|", line)]
if len(confirmed_lines) != 9:
    problems.append(f"Notes priority rows {len(confirmed_lines)}")
for line in confirmed_lines:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if len(cells) < 7 or not all(cells[1:7]):
        problems.append(f"incomplete finding row {line[:80]}")

functional = set(re.findall(r"\|\s*(AR-F\d{2})\s*\|", docs["Software_requirement_specification.md"]))
quality = set(re.findall(r"\|\s*(AR-Q\d{2})\s*\|", docs["Software_requirement_specification.md"]))
if functional != {f"AR-F{x:02d}" for x in range(1, 9)}:
    problems.append(f"functional requirement IDs {functional}")
if quality != {f"AR-Q{x:02d}" for x in range(1, 5)}:
    problems.append(f"quality requirement IDs {quality}")
for number in range(1, 8):
    if f"W{number:02d}" not in docs["Architectural_&_Functional_Analysis.md"]:
        problems.append(f"architecture missing W{number:02d}")
    if f"W{number:02d}" not in docs["User_manual.md"]:
        problems.append(f"manual missing W{number:02d}")

for term in ["Draw event", "TS / position", "EventID", "StatGrid", "Checkpoint",
             "Portfolio", "CLI", "GUI", "PCE-NARX", "MILP", "CSV", "JSON / SVG"]:
    if term not in read("glossary.md"):
        problems.append(f"glossary missing {term}")

for name in ["README.md", "AS-IS.md", "Architectural_&_Functional_Analysis.md",
             "Software_requirement_specification.md", "Notes.md", "User_manual.md"]:
    if "glossary.md#shared-glossary" not in docs[name]:
        problems.append(f"{name} has no shared glossary link")
if "aggregate **failed**" not in docs["AS-IS.md"] and "aggregate **failed**" not in docs["README.md"]:
    problems.append("aggregate failure not prominently preserved")

print(f"files={len(inventory)} modules={len(modules)} entrypoints={len(entrypoints)} "
      f"import_sites={len(edges)} confirmed={states['Confirmed']} candidates={states['Candidate']} "
      f"functional_requirements={len(functional)} quality_requirements={len(quality)} problems={len(problems)}")
for problem in problems:
    print(problem)
sys.exit(bool(problems))
