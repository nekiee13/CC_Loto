# Epic 3 architecture reconstruction status

| Task | Status | Evidence / limit |
| --- | --- | --- |
| T3.1 module graph | Done, static | 110 modules and 217 direct internal import sites in `../evidence/module_edges.csv`; all modules, including 41 with zero outgoing imports, are represented. Imports inside functions and conditional branches are flagged. Dynamic imports are not edges. |
| T3.2 components | Done, inferred | Every module belongs to exactly one of eight analysis components in `../evidence/module_graph_nodes.csv`; purposes/boundaries in `components.md`. |
| T3.3 context/component diagrams | Partial | D-03 and D-04 drafted with source-backed nodes/arrows; local Mermaid renderer unavailable, so syntax/render is not verified. D-04 component arrows were checked against graph component pairs. |
| T3.4 cycles/layers | Done, static | AST graph and jCodeMunch both found zero import cycles. No static reverse import from core/optimizer into entry points/webapp; dynamic paths remain open. |
| T3.5 outside interfaces | Partial | 189 AST call-site candidates across 58 files, with major boundaries manually checked in `external_interfaces.md`. Candidate list contains possible false positives and is not exhaustive for dependency behavior. |
| T3.6 data model | Done, static | 21 product/auxiliary top-level classes, 16 with declared fields, in `../evidence/data_model.csv`; principal structures and relationships in `data_model.md` and D-08. |
| T3.7 design choices | Done, static | Eight observed/inferred patterns with current-file evidence in `design_choices.md`. |

Draft diagrams: [D-03](../diagrams/drafts/D-03.md), [D-04](../diagrams/drafts/D-04.md),
[D-05](../diagrams/drafts/D-05.md), [D-08](../diagrams/drafts/D-08.md). D-05's ten selected
module arrows were individually checked against `module_edges.csv`; all ten have one current
import site. No product/runtime command has been executed. E2 claim coverage and E1 settings
effects remain open and are carried into later analysis.
