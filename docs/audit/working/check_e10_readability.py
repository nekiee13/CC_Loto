"""Screen narrative sentences; tables, headings and diagram code are reviewed separately."""

from pathlib import Path
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")


ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "AS-IS.md", "Architectural_&_Functional_Analysis.md",
        "Software_requirement_specification.md", "Notes.md", "User_manual.md"]
for name in DOCS:
    text = (ROOT / name).read_text(encoding="utf-8")
    inside_fence = False
    long = []
    for line_no, line in enumerate(text.splitlines(), 1):
        if line.startswith("```"):
            inside_fence = not inside_fence
        if inside_fence or not line.strip() or line.startswith(("|", "#", "<", "- ")):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            count = len(re.findall(r"\b[\w-]+\b", sentence))
            if count > 25:
                long.append((line_no, count, sentence))
    print(f"{name}: narrative_sentences_over_25={len(long)}")
    for line_no, count, sentence in long:
        print(f"  {line_no}: {count}: {sentence[:180]}")
