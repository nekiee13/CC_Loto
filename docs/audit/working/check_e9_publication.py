"""Check E9 document links, required diagrams, and shared audit navigation."""

from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "README.md", "AS-IS.md", "Architectural_&_Functional_Analysis.md",
    "Software_requirement_specification.md", "Notes.md", "User_manual.md",
]
problems: list[str] = []
links = 0
for name in FILES:
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    if "How to read this:" not in text.split("\n\n", 2)[1]:
        problems.append(f"{name}: missing opening reading note")
    if "glossary.md#shared-glossary" not in text:
        problems.append(f"{name}: missing shared glossary link")
    if "B-20261115-1345" not in text.split("\n\n", 2)[1]:
        problems.append(f"{name}: missing opening baseline")
    for target in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", text):
        if target.startswith(("https://", "http://", "mailto:")):
            continue
        links += 1
        relative = target.split("#", 1)[0]
        if relative and not (ROOT / relative).exists():
            problems.append(f"{name}: broken link {target}")

expected = {1: "AS-IS.md", 2: "AS-IS.md", 10: "Notes.md"}
expected.update({number: "Architectural_&_Functional_Analysis.md" for number in range(3, 10)})
blocks = 0
for number, name in expected.items():
    source = (ROOT / "diagrams" / f"D-{number:02d}.md").read_text(encoding="utf-8")
    destination = (ROOT / name).read_text(encoding="utf-8")
    original = re.findall(r"```mermaid\s*\n(.*?)\n```", source, re.S)
    copied = re.findall(r"```mermaid\s*\n(.*?)\n```", destination, re.S)
    for block in original:
        blocks += 1
        if copied.count(block) != 1:
            problems.append(f"{name}: D-{number:02d} Mermaid block missing or repeated")
    if number == 2:
        trees = re.findall(r"```text\s*\n(.*?)\n```", source, re.S)
        for tree in trees:
            if tree not in destination:
                problems.append("AS-IS.md: D-02 tree differs from source")

if blocks != 15:
    problems.append(f"expected 15 source Mermaid blocks, found {blocks}")
print(f"documents={len(FILES)} local_links={links} mermaid_blocks={blocks} problems={len(problems)}")
for problem in problems:
    print(problem)
sys.exit(bool(problems))
