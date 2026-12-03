"""Extract only E8 Mermaid blocks to the approved external runtime render folder."""

from __future__ import annotations

import hashlib
import csv
import json
import re
from pathlib import Path


AUDIT = Path(__file__).resolve().parents[1]
RUNTIME = Path(r"<external-temp>\CC_Loto_Audit_20261115\runtime")
OUT = RUNTIME / "diagram_render"
expected = {f"D-{i:02d}" for i in range(1, 11)} - {"D-02"}
with (AUDIT / "evidence/diagram_source_hashes.csv").open(encoding="utf-8", newline="") as handle:
    frozen = {row["diagram_file"]: row["sha256"] for row in csv.DictReader(handle)}
if set(frozen) != {f"D-{i:02d}.md" for i in range(1, 11)}:
    raise SystemExit("Frozen E8 diagram manifest does not contain exactly D-01 through D-10")
for name, digest in frozen.items():
    current = hashlib.sha256((AUDIT / "diagrams" / name).read_bytes()).hexdigest()
    if current != digest:
        raise SystemExit(f"E8 diagram changed after frozen review: {name}")
records = []
for diagram in sorted(expected):
    source = AUDIT / "diagrams" / f"{diagram}.md"
    content = source.read_text(encoding="utf-8")
    blocks = re.findall(r"```mermaid\s*\n(.*?)```", content, re.S)
    if not blocks:
        raise SystemExit(f"No Mermaid block in {source}")
    for number, block in enumerate(blocks, 1):
        records.append((diagram, number, source, block.strip() + "\n"))

if len(records) != 15:
    raise SystemExit(f"Expected 15 Mermaid blocks, found {len(records)}")

OUT.mkdir(parents=True, exist_ok=True)
manifest = []
for diagram, number, source, block in records:
    target = OUT / f"{diagram}-{number:02d}.mmd"
    target.write_text(block, encoding="utf-8")
    manifest.append(
        {
            "diagram": diagram,
            "block": number,
            "source": str(source),
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "input": str(target),
            "input_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        }
    )
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
print(f"mermaid_files={len(records)} output={OUT}")
