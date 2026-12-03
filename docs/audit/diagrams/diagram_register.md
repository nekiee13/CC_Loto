# Diagram register — B-20261115-1345

Ten reviewed versions and their drafts exist. D-02 is a validated plain text tree. The other nine files contain **15 Mermaid blocks**, all rendered to nonempty, parseable SVGs with the owner-approved Mermaid CLI in `<project-conda-env>`. The first pass had two D-06 parse failures; the corrected W03/W04 blocks passed a targeted rerender. Static source/graph checks below support content; D-04 later received a graphical viewer inspection in its visual pilot, while the other diagrams retain the layout-inspection limit. The G2 owner approval covered D-04 as a working architecture picture, while E8 validation is recorded here separately.

| ID | Title and type | Evidence | Draft | Content-review version / status | Intended deliverable |
|---|---|---|---|---|---|
| D-01 | Repository mind map; mindmap | `evidence/file_inventory.csv` | [v1](drafts/D-01.md) | [v2](D-01.md), **Validated** by content check and SVG render | AS-IS |
| D-02 | Annotated folder tree; text tree | `evidence/file_inventory.csv` | [v1](drafts/D-02.md) | [v2](D-02.md), **Validated** plain text | AS-IS |
| D-03 | System context; flowchart | `working/external_interfaces.md`, `evidence/diagram_node_inventory.csv` | [v1](drafts/D-03.md) | [v2](D-03.md), **Validated** by node trace and SVG render | Architectural and Functional Analysis |
| D-04 | Components and links; flowchart | `working/components.md`, `evidence/module_edges.csv` | [v1](drafts/D-04.md) | [v2](D-04.md), **Validated** by 13 arrows and SVG render; G2 working map approved | Architectural and Functional Analysis |
| D-05 | Selected module dependencies; flowchart | `evidence/module_edges.csv`, `evidence/module_graph.dot` | [v1](drafts/D-05.md) | [v2](D-05.md), **Validated** by 10 arrows and SVG render | Architectural and Functional Analysis |
| D-06 | Seven main workflows; sequence diagrams | `working/E4_workflows.md` | [v1](drafts/D-06.md) | [v3](D-06.md), **Validated** by seven SVG renders after W03/W04 correction | Architectural and Functional Analysis |
| D-07 | Data flow; flowchart | `working/E5_data_integrity.md`, `evidence/diagram_node_inventory.csv` | [v1](drafts/D-07.md) | [v2](D-07.md), **Validated** by node trace and SVG render | Architectural and Functional Analysis |
| D-08 | Data model; class diagram | `evidence/data_model.csv`, `opt/opt_engine.py` | [v1](drafts/D-08.md) | [v2](D-08.md), **Validated** by class/source review and SVG render | Architectural and Functional Analysis |
| D-09 | Entry points and reached modules; flowchart | `evidence/entry_points.csv`, `evidence/diagram_node_inventory.csv` | [v1](drafts/D-09.md) | [v2](D-09.md), **Validated** by node trace and SVG render | Architectural and Functional Analysis |
| D-10 | Findings by affected area; flowchart | `evidence/evidence_register.csv` | [v2](drafts/D-10.md) | [v3](D-10.md), **Validated** for current nine confirmed/two candidate IDs and SVG render; recheck at E10 | Notes |

Each content-review file contains a one-to-three-line change note. D-04's G2 review did not request a content change; v2 rechecks all displayed arrows. The E9 review documents now embed D-01/D-02 in `../AS-IS.md`, D-03 through D-09 in `../Architectural_&_Functional_Analysis.md`, and D-10 in `../Notes.md`. Their source blocks were compared exactly by `working/check_e9_publication.py`; E10 publication checks remain open. D-05 is a selected view; the complete graph is `../evidence/module_graph.dot`.

## Validation record

| Check | Command/method | Result |
|---|---|---|
| Direct import arrows | `python docs/audit/working/check_diagram_edges.py` | exit 0; D-04 **13/13** and D-05 **10/10** arrow lines parsed and matched `module_edges.csv`; zero unparsed/unmatched. The earlier 12-arrow count missed D-04's node-declaration arrow and is superseded. |
| Context/data/entry nodes | `python docs/audit/working/check_diagram_nodes.py` | exit 0; D-03 7/7, D-07 14/14, D-09 17/17 nodes mapped to scoped inventory paths and in-range current source references; 38 total rows, zero errors. This is structural trace, not full semantic proof. |
| Full graph export | `python docs/audit/working/check_graph_export.py` | exit 0; DOT 110/110 nodes and 217/217 import sites match E3 CSVs, with component, path, and current line count attributes; zero errors. |
| Required set and readability | `python docs/audit/working/check_diagram_set.py` | exit 0; 10 draft/final pairs, 15 Mermaid blocks in nine files, seven W01–W07 sequence diagrams, node/participant count ≤25 per block; D-10 IDs and nine confirmed count match the evidence register, zero problems. |
| Rendering | Owner-approved `render_e8_mermaid_conda.ps1` then scoped `rerender_e8_d06.ps1`; `python docs/audit/working/check_render_outputs.py` | Initial entry exit 1: 13/15 blocks passed; D-06 blocks 3/4 failed parser. Targeted rerender entry exit 0: 2/2 passed. Final check exit 0: 15/15 current SVGs nonempty and parseable XML, input/source hashes matched, zero errors. Full logs and SVGs at external `<external-temp>\CC_Loto_Audit_20261115\runtime\diagram_render`; detail in `../evidence/E8_mermaid_render_attempt.md` and `../evidence/E8_D06_rerender_result.md`. |

The validated versions can now be embedded in E9 deliverables. D-10 counts must be rechecked after E10 second-pass classification. No product/output/cache data is embedded in these diagrams. Graphical layout inspection remains a stated E8 limit; successful CLI SVG rendering proves syntax, and the content checks prove only their stated static relationships.

A later [D-04 visual pilot](../working/D04_visual_pilot_result.md) compared the original Mermaid render with Pele and an editorial fan-out draft. Its three previews were visually inspected and both new views passed the 7-component/13-link content check. The pilot does not replace canonical D-04 or remove the visual-layout limit for the other diagrams.
