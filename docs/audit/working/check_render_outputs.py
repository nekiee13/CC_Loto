"""Verify all E8 rendered SVGs and literal first-run/recheck exit records."""

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(r"<external-temp>\CC_Loto_Audit_20261115\runtime\diagram_render")
manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
with (ROOT / "render_exits.csv").open(encoding="utf-8-sig", newline="") as handle:
    original = {row["diagram_block"]: row for row in csv.DictReader(handle)}
with (ROOT / "rerender_exits.csv").open(encoding="utf-8-sig", newline="") as handle:
    rerun = {row["diagram_block"]: row for row in csv.DictReader(handle)}

errors = []
for record in manifest:
    stem = f"{record['diagram']}-{record['block']:02d}"
    input_path = Path(record["input"])
    svg = ROOT / f"{stem}.svg"
    source = Path(record["source"])
    if hashlib.sha256(input_path.read_bytes()).hexdigest() != record["input_sha256"]:
        errors.append(f"{stem}: input hash changed")
    current_blocks = re.findall(r"```mermaid\s*\n(.*?)```", source.read_text(encoding="utf-8"), re.S)
    if record["block"] > len(current_blocks):
        errors.append(f"{stem}: current source block missing")
    else:
        current_block = current_blocks[record["block"] - 1].strip() + "\n"
        if current_block != input_path.read_text(encoding="utf-8"):
            errors.append(f"{stem}: current Mermaid block changed after render")
    exit_row = rerun.get(stem, original.get(stem))
    if exit_row is None or exit_row["exit"] != "0":
        errors.append(f"{stem}: latest render exit is not zero")
    if not svg.is_file() or svg.stat().st_size == 0:
        errors.append(f"{stem}: SVG missing or empty")
        continue
    try:
        tree = ET.parse(svg)
        if tree.getroot().tag.rsplit("}", 1)[-1] != "svg":
            errors.append(f"{stem}: XML root is not SVG")
    except ET.ParseError:
        errors.append(f"{stem}: SVG XML parse failed")

print(
    f"manifest_blocks={len(manifest)} original_passes={sum(r['exit']=='0' for r in original.values())} "
    f"targeted_rerender_passes={sum(r['exit']=='0' for r in rerun.values())} "
    f"svg_files={len(list(ROOT.glob('D-*.svg')))} errors={len(errors)}"
)
for error in errors:
    print(error)
raise SystemExit(1 if errors else 0)
