# E3 visible design choices (static)

These are Observed file/manifest structures or Inferred organizing patterns, with no quality
judgment. A pattern break is recorded here only when current evidence establishes one.

| Choice / pattern | Label | Evidence | Current qualification |
| --- | --- | --- | --- |
| Installable package with root compatibility shims | Observed | `pyproject.toml:1-42 @ B-20261115-1345`; `run_cli.py:1-17 @ B-20261115-1345` | `dynamix` lives under `src/`, `opt` at root. |
| Layered native unittest runner | Observed | `run_tests.py:29-53,118-147 @ B-20261115-1345` | Optional layer excluded by default. |
| Event-order identity rather than calendar-date identity by default | Observed | `src/dynamix/constants.py:114-129 @ B-20261115-1345` | Data behavior still needs E5 review. |
| Optional model families fail soft on missing dependencies | Inferred | `pyproject.toml:24-29 @ B-20261115-1345`; model import guards in `src/dynamix/dynamix_core.py:37-75 @ B-20261115-1345` | Runtime fallback unverified. |
| Two GUI surfaces, Tkinter and Streamlit | Observed | `pyproject.toml:27-39 @ B-20261115-1345`; `gui.py:1-17 @ B-20261115-1345`; `src/dynamix/webapp/launch.py:1-37 @ B-20261115-1345` | Separate launch behavior. |
| Root `opt/` strategy registry with opt-in evolutionary choice | Observed | `opt/opt_config.py:9-15,153-156 @ B-20261115-1345` | Strategy behavior belongs to E4. |
| Atomic state write using temporary files | Observed | `opt/opt_state.py:21-66 @ B-20261115-1345` | Crash/recovery behavior unverified. |
| Per-run output directories and report records | Inferred | `src/dynamix/entrypoints/orchestrator.py:384-395 @ B-20261115-1345`; `opt/opt_config.py:86-96 @ B-20261115-1345` | Exact lifecycle belongs to E4. |

No import-level cycle or obvious reverse dependency from the forecast/data core into entry
points or webapp was found in `../evidence/module_edges.csv`. Dynamic dispatch, subprocesses,
and runtime callbacks remain untraced. The stale architecture prose at
`docs/architecture.md:6-7 @ B-20261115-1345` breaks current documentation consistency and is
tracked as F-001, not a product design defect.
