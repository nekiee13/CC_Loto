"""Check audit-root source locations and print a reproducible semantic-review sample."""

from collections import Counter
from pathlib import Path
import re
import sys


REPO = Path(__file__).resolve().parents[3]
AUDIT = REPO / "docs" / "audit"
DOCS = [
    "README.md", "AS-IS.md", "Architectural_&_Functional_Analysis.md",
    "Software_requirement_specification.md", "Notes.md", "User_manual.md",
]
PATTERN = re.compile(r"(?P<path>[A-Za-z0-9_./-]+\.(?:py|md|toml|txt|lock|yml)):(?P<first>\d+)(?:-(?P<last>\d+))?")


def main() -> int:
    refs: list[tuple[str, int, str, int, int]] = []
    issues: list[str] = []
    for name in DOCS:
        for doc_line, line in enumerate((AUDIT / name).read_text(encoding="utf-8").splitlines(), 1):
            for match in PATTERN.finditer(line):
                path = match["path"]
                first = int(match["first"])
                last = int(match["last"] or first)
                refs.append((name, doc_line, path, first, last))
                source = REPO / path
                if not source.is_file():
                    issues.append(f"{name}:{doc_line}: missing {path}")
                elif not 1 <= first <= last <= len(source.read_text(encoding="utf-8").splitlines()):
                    issues.append(f"{name}:{doc_line}: out of range {path}:{first}-{last}")

    unique = list(dict.fromkeys((path, first, last) for _, _, path, first, last in refs))
    print(f"reference_occurrences={len(refs)} unique_locations={len(unique)} structural_errors={len(issues)}")
    print("by_document=" + ", ".join(f"{name}:{count}" for name, count in Counter(r[0] for r in refs).items()))
    for issue in issues:
        print(issue)
    # Every fifth first-occurrence location, plus the high-severity F-010 lock path.
    sample = [reference for index, reference in enumerate(unique) if index % 3 == 0]
    for reference in unique:
        if reference[0] == "requirements.lock" and reference not in sample:
            sample.append(reference)
    print(f"semantic_sample_locations={len(sample)}")
    for path, first, last in sample:
        print(f"{path}:{first}-{last}")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
