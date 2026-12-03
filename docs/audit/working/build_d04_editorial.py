"""Build an audit-local presentation pilot from Diagram Design's Mermaid IR."""

import argparse
import html
import json
from pathlib import Path


EXPECTED_NODES = {"R", "E", "C", "B", "O", "W", "T"}
EXPECTED_EDGES = {
    ("T", "E"), ("T", "C"), ("T", "B"), ("T", "O"), ("T", "W"),
    ("R", "E"), ("R", "B"), ("R", "W"),
    ("E", "C"), ("E", "B"), ("E", "O"),
    ("B", "C"), ("W", "C"),
}
SOURCE_ORDER = ["T", "R", "E", "B", "W"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ir", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    data = json.loads(args.ir.read_text(encoding="utf-8"))
    if data["diagrams_total"] != 1:
        raise ValueError("Expected exactly one Mermaid diagram")
    diagram = data["diagrams"][0]
    labels = {node["id"]: node["label"] for node in diagram["nodes"]}
    if set(labels) != EXPECTED_NODES | {"Product"}:
        raise ValueError(f"Unexpected nodes: {sorted(labels)}")
    pairs = [(edge["source"], edge["target"]) for edge in diagram["edges"]]
    if len(pairs) != 13 or set(pairs) != EXPECTED_EDGES:
        raise ValueError(f"Unexpected links: {pairs}")

    rows = []
    for source in SOURCE_ORDER:
        targets = [target for start, target in pairs if start == source]
        links = "".join(
            '<li class="link" data-source="{}" data-target="{}">'
            '<svg viewBox="0 0 42 18" aria-hidden="true"><path d="M1 9 H35"/>'
            '<path d="M29 3 L36 9 L29 15"/></svg>'
            '<span>{}</span></li>'.format(source, target, html.escape(labels[target]))
            for target in targets
        )
        group = "verification" if source == "T" else "product"
        rows.append(
            '<section class="row {}" aria-label="{} imports">'
            '<div class="source"><span class="id">{}</span><strong>{}</strong></div>'
            '<ul class="targets">{}</ul></section>'.format(
                group, html.escape(labels[source]), source,
                html.escape(labels[source]), links
            )
        )

    markup = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>D-04 · Direct import map · visual pilot</title>
<style>
:root{--paper:#f5f5f5;--surface:#fff;--ink:#2d3142;--muted:#4f5d75;--soft:#5a6580;--rule:#c9cbd1;--accent:#bf4520;--tint:#f9eae5}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.45 system-ui,"Segoe UI",sans-serif}
main{max-width:1160px;margin:0 auto;padding:48px 36px 56px}
.eyebrow{font:700 11px/1.2 ui-monospace,Consolas,monospace;letter-spacing:.15em;color:var(--accent);text-transform:uppercase}
h1{font:400 clamp(32px,4vw,52px)/1.08 Georgia,serif;letter-spacing:-.025em;margin:12px 0 14px}
.dek{max-width:75ch;color:var(--muted);margin:0 0 36px;font-size:16px}
.meta{display:flex;gap:28px;align-items:center;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:15px 0;margin-bottom:28px;color:var(--muted);font-size:13px}
.meta strong{color:var(--ink);font-size:18px}.band{font:700 11px ui-monospace,Consolas,monospace;letter-spacing:.14em;color:var(--soft);text-transform:uppercase;margin:28px 0 12px}
.row{display:grid;grid-template-columns:250px 1fr;gap:20px;align-items:start;padding:18px 20px;margin:9px 0;background:var(--surface);border:1px solid var(--rule);border-radius:8px}
.row.verification{border-left:4px solid var(--accent)}.row.product{border-left:4px solid var(--muted)}
.source{display:flex;align-items:center;gap:12px;min-height:40px}.source strong{font-size:16px;line-height:1.25}.id{display:inline-grid;place-items:center;min-width:30px;height:30px;border-radius:5px;background:var(--tint);color:var(--accent);font:700 12px ui-monospace,Consolas,monospace}
.targets{list-style:none;display:flex;flex-wrap:wrap;gap:10px 12px;margin:0;padding:0}.link{display:flex;align-items:center;gap:8px;min-height:40px;padding:5px 12px 5px 5px;background:var(--paper);border:1px solid #e0e1e5;border-radius:5px;font-size:13px;font-weight:600;white-space:nowrap}
.link svg{width:42px;height:18px;flex:none;fill:none;stroke:var(--muted);stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
footer{border-top:1px solid var(--rule);margin-top:32px;padding-top:17px;color:var(--muted);font-size:12px}footer strong{color:var(--ink)}
@media(max-width:760px){main{padding:28px 16px}.row{grid-template-columns:1fr;gap:10px}.meta{flex-wrap:wrap;gap:8px 22px}.link{white-space:normal}}
</style></head><body><main>
<div class="eyebrow">Architecture / D-04 / presentation pilot</div>
<h1>Who imports whom</h1>
<p class="dek">Seven audit components and thirteen direct internal import relationships. Read each row from its source on the left to the imported components on the right.</p>
<div class="meta"><span><strong>7</strong> components</span><span><strong>13</strong> import links</span><span>Static source evidence · B-20261115-1345</span></div>
<div class="band">Verification outside the product boundary</div>
""" + rows[0] + """
<div class="band">Product components</div>
""" + "\n".join(rows[1:]) + """
<footer><strong>Reading key:</strong> every arrow means “source imports target” in the audited Python source. These are static import links, not runtime calls or data flow. Optimizer and Forecast and data core have no outgoing links in this selected component view. Canonical source: D-04.md; this layout is a presentation draft.</footer>
</main></body></html>
"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(markup, encoding="utf-8")
    print(f"wrote {args.output}; components=7 links={len(pairs)}")


if __name__ == "__main__":
    main()
