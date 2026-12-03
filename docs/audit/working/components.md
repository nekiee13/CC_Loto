# E3 inferred component boundaries

Each of the 110 approved Python modules belongs to exactly one row below in
`../evidence/module_graph_nodes.csv`. These are analysis groupings inferred from current paths
and import edges, not a declared architecture contract. Test and auxiliary modules remain in
the graph but are shown outside the product box in D-04.

| Component | Modules | Job and boundary reason |
| --- | ---: | --- |
| Forecast/data core | 8 | Shared data loading, constants, model families, candidate construction, and plotting under `src/dynamix/` apart from entry points, backtest, and webapp. |
| Backtest and StatGrid | 1 | `dynamix.stat` carries rolling-origin evaluation and StatGrid export; split because it is a major workflow and has a separate console command. |
| Application entry points | 5 | `dynamix.entrypoints.*` translates CLI/GUI invocations into product calls. |
| Optimizer | 9 | Root `opt/` package owns candidate evaluation, calibration, strategies, state, and diagnostics; it is separately discovered by packaging. |
| Webapp | 10 | `dynamix.webapp.*` provides Streamlit data, results, runner, and UI modules. |
| Root shims and runner | 7 | Compatibility entry files and `run_tests.py` at repository root; thin dispatch or test discovery. |
| Verification | 66 | Test modules and helpers under `tests/`; audit graph includes their imports but product diagrams distinguish them. |
| Auxiliary tools | 4 | Product QA, Darts diagnostic, maintenance installer, and StatGrid merge under selected `tools/`; not part of the main runtime package. |

The import graph has 217 direct internal import sites and 41 modules with zero outgoing internal
imports. Each zero-outgoing module has a row in `module_edges.csv` marked as such. AST import
analysis found zero multi-module cycles; jCodeMunch independently reported zero. Dynamic
imports, string dispatch, subprocess calls, and plugin loading are outside this import graph.
