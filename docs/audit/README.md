# CC_Loto codebase audit — E9 review index

How to read this: the six audit documents describe **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`, with a pre-existing dirty worktree. E10 validation is recorded in the [completion report](working/completion_report.md). The owner [accepted all six documents as a bounded as-is audit](working/G4_owner_decision.md) at G4. The shared [glossary](glossary.md#shared-glossary) defines domain terms. The product's root `README.md` remains the current project entry point.

## Publication note

This is the owner-accepted historical audit at baseline `bda0db3`, alongside the
[current finding resolution register](working/current_resolution.md). The register
tracks later fixes and review evidence; it does not revise the baseline audit.
Machine-specific repository, environment, interpreter, and temporary paths in
the published audit and plan use `<repo-root>`, `<project-conda-env>`,
`<user-python-root>`, and `<external-temp>` placeholders. Historical script hashes
and execution results refer to the original scripts as run. The published script
copies have those paths redacted and are evidence, not ready-to-run commands.

DynaMix is an installable Python forecasting package with seven draw series, backtesting/StatGrid export, and portfolio optimization (`pyproject.toml:5-10,32-39`, `README.md:3-10 @ B-20261115-1345`). This audit found **131 classified in-scope files**, **110 parsed Python files**, and **74 entry records** (`working/inventory_summary.md`, `evidence/entrypoint_traces.csv`). The approved default test aggregate **failed**: 191 tests, two failures, one error, six skips (`evidence/E7_runtime_results.md`). No full real-data forecast was run.

## Quick start and layout

Use Python 3.11 or newer. The product manifest supports `python -m pip install -e .`;
the audit did **not verify** that editable install on a clean user machine. The exact
`python -m dynamix.entrypoints.run_cli --help` command **passed in T7** on the isolated
Windows Python 3.13 environment. A full forecast was **not run**. Follow the
[user manual](User_manual.md) for input shape, workflows, and each command's verification label.

Product code is under `src/dynamix/` and `opt/`; `tests/` holds the layered unittest suite.
`docs/audit/` holds this descriptive review, its evidence, and diagram sources. The root
[README](../../README.md) remains the product entry point.

## Read by purpose

| Question | Document |
|---|---|
| What exists and what was observed? | [AS-IS](AS-IS.md) |
| How is it built and how do workflows connect? | [Architecture and functional analysis](Architectural_&_Functional_Analysis.md) |
| Which behaviors trace to code and tests? | [Reconstructed requirements](Software_requirement_specification.md) |
| What findings and decisions need attention? | [Notes](Notes.md) |
| How does an operator use it, and what was verified? | [User manual](User_manual.md) |

The product README's three-stage overview, input schema, entry commands, output location, configuration names, and native test-runner guidance were retained as sourced audit content. Outdated “no install step” and old test-state claims in historical documents were not copied as current facts; the audit records dated history separately. The product README and controlled plans were not edited.

## Current audit limits

Ten diagram versions have current-evidence validation, including 15 successful Mermaid SVG renders (`diagrams/diagram_register.md`). The approved G3 command-scoped Git-ownership contract recheck passed 31 tests (`evidence/G3_contract_recheck_result.md`); the earlier default aggregate remains failed. The six E9 review files are present, E10 checks are recorded in the [completion report](working/completion_report.md), and G4 bounded acceptance is recorded. The owner has decided malformed-input and local-checkpoint policies; product fixes and the dependency pin decision remain open (`working/open_questions.md`, `Notes.md`).
