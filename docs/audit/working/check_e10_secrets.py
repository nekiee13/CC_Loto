"""Screen audit text outputs for embedded credential values; print counts only."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".md", ".py", ".csv", ".json", ".txt", ".dot", ".html", ".svg", ".ps1"}
PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"][A-Za-z0-9_./+\-=]{16,}['\"]"),
    re.compile(r"\b(?:ghp_|github_pat_|sk_live_|AKIA)[A-Za-z0-9_]{16,}\b"),
)
files = 0
hits = 0
for path in ROOT.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in TEXT:
        continue
    files += 1
    data = path.read_text(encoding="utf-8", errors="replace")
    if path == Path(__file__).resolve():
        continue
    hits += sum(len(pattern.findall(data)) for pattern in PATTERNS)
print(f"text_files={files} credential_pattern_hits={hits}")
raise SystemExit(0 if hits == 0 else 1)
