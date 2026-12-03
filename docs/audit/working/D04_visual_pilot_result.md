# D-04 visual pilot result — 2026-11-16

Scope: owner-authorized presentation pilot using the two cloned tools. Canonical
`diagrams/D-04.md`, `evidence/module_edges.csv`, and product files were not edited.
The vendor clones were read-only. The temporary build and full logs are under
`<external-temp>\CC_Loto_D04_Visual_Pilot_20261116`.

## Outputs for owner review

| View | Artifact | Observation |
| --- | --- | --- |
| Original Mermaid CLI | [PNG](../diagrams/pilots/D-04-mermaid-baseline.png) | Wide 1631 px graph with 13 crossing/routed labeled imports. |
| Pele | [SVG](../diagrams/pilots/D-04-pele.svg), [PNG](../diagrams/pilots/D-04-pele.png) | Wide 1458 px graph; all nodes and links present; lighter curves and borders, but still dense at document width. |
| Editorial fan-out | [HTML](../diagrams/pilots/D-04-editorial.html), [PNG](../diagrams/pilots/D-04-editorial.png) | A compact source-to-target view makes the 13 directions easier to scan. Repeating target labels makes the global graph topology less immediate. This is a presentation draft based on Diagram Design's text extractor and style reference, not an installed/activated agent skill. |

Pele rendered from its locally built source clone; no Obsidian application was used.
The editorial HTML has inline CSS and SVG arrows, no external font, script, or network resource.
Visual screenshots were opened and inspected at 1800 px (Pele and Mermaid) and 1250 px
(editorial): labels and arrows were visible, and no content was clipped.

## Validation and limits

| Command/check | Literal result |
| --- | --- |
| `python vendor/diagram-design/skills/diagram-design/scripts/mermaid_extract.py docs/audit/diagrams/D-04.md --json --out <runtime>/D-04.ir.json` | exit 0; 8 IR nodes including the Product container, 13 edges. |
| `npm.cmd ci --ignore-scripts --fetch-retries=0 --fetch-timeout=30000` in temporary Pele source copy | exit 0; 73 packages installed, 7 dependency audit warnings (2 moderate, 5 high); no product dependency changed. Initial sandbox attempt was interrupted while waiting for network; the approved unsandboxed retry completed. |
| `npm.cmd run build` in temporary Pele source copy | exit 1: build script could not spawn `npx` on this Windows setup. Its `dist/pele.js` bundle was produced before that final step. An initial sandboxed attempt also failed local file resolution. |
| `node_modules/.bin/tsc.cmd -p tsconfig.json` in temporary Pele source copy | exit 0; completes the build script's pending type check directly. |
| `node <runtime>/render_pele.mjs` | exit 0; produced 9070-byte D-04 SVG. |
| `node <runtime>/screenshots.mjs`; `node <runtime>/screenshot_editorial.mjs` | exits 0 and 0; three screenshots produced. |
| `python -B docs/audit/working/build_d04_editorial.py <runtime>/D-04.ir.json docs/audit/diagrams/pilots/D-04-editorial.html` | exit 0; 7 component labels and 13 import links represented. |
| `python -B docs/audit/working/verify_d04_visual_pilot.py <runtime>/D-04.ir.json docs/audit/diagrams/pilots/D-04-pele.svg docs/audit/diagrams/pilots/D-04-editorial.html` | exit 0; both outputs contain 7/7 components and the exact 13/13 distinct source-target pairs. |
| `python -B docs/audit/working/check_diagram_edges.py` | exit 0; canonical D-04 13/13, D-05 10/10 arrows parsed and matched. |
| `python -B docs/audit/working/check_diagram_set.py` | exit 0; 15 Mermaid blocks, 9 confirmed and 2 candidate findings, 0 problems. |
| `python -B docs/audit/working/verify_baseline.py` | exit 1; 45 recorded pre-audit hashes had no mismatch, but outside-audit Git status grew from 45 to 47 rows because `vendor/diagram-design/` and `vendor/pele/` were cloned by the owner after that baseline. The frozen baseline and verifier were not changed to hide this addition. |

The editorial form is a different presentation of the same static relationships. It has not
replaced D-04 or advanced any audit gate. Neither tool has been added to product dependencies
or to repo-local agent infrastructure. Native product tests were not run because this pilot
changes no product code or behavior.
