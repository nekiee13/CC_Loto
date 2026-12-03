# CC_Loto as-is audit — E9 review version

How to read this: **Observed** marks a claim supported by a current file or approved run. **Inferred** marks an untested source-based conclusion. **Unknown** means evidence is insufficient. This audit describes baseline **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`. The pre-existing dirty worktree is recorded in [baseline.md](working/baseline.md). The shared [glossary](glossary.md#shared-glossary) defines domain terms. The owner accepted this audit document at G4, with the [bounded-audit limits](working/G4_owner_decision.md).

## Purpose and state

**Observed:** `pyproject.toml:5-10,32-39 @ B-20261115-1345` defines the installable `dynamix-lottery` package and five console entry points. **Inferred:** the project uses seven ordered draw series for forecasting, backtesting, and ticket selection. Sources: `README.md:3-10`, `docs/SRS.md:23-29`, `src/dynamix/constants.py:94-118`, `opt/opt_config.py:103-104 @ B-20261115-1345`. **Unknown:** predictive efficacy and full workflow correctness; no real forecasting job ran.

**Observed:** `DATA.csv` is a tracked product input, but its contents were excluded from this audit (`AGENTS.md`, `docs/plans/CC_Loto_Codebase_Audit_Plan.md:79-109 @ B-20261115-1345`). The G3 run used an invented 240-row CSV outside the repository (`evidence/E7_runtime_results.md`).

## Inventory

**Observed:** the scoped inventory classifies **131 files**: 33 source, 66 test/helper, 11 script, 16 document, and 5 configuration. Sources: `evidence/file_inventory.csv`, `working/inventory_summary.md @ B-20261115-1345`. The AST inventory parsed **110/110 Python files** with zero errors and recorded 1,219 defined symbol rows (`working/E1_summary.md`). All **74 entry records** have a first-hop trace (`evidence/entrypoint_traces.csv`). Dynamic callbacks and test dispatch remain limited (`working/E4_workflows.md`).

**Observed:** the module graph has **110 nodes** and **217 direct internal import sites** in eight inferred components. The AST graph has zero import cycles (`working/E3_summary.md`, `evidence/module_edges.csv @ B-20261115-1345`). These are static measurements, not runtime coverage.

### D-01 — Repository mind map — v2 content review

**Observed:** [D-01](diagrams/D-01.md) was checked against the scoped file inventory. Read branches as repository areas, not a call path.

```mermaid
mindmap
  root((CC_Loto))
    Product
      src/dynamix
        forecasting
        entrypoints
        webapp
      opt
        optimization
      root shims
    Verification
      tests
      run_tests.py
      CI
    Documents
      README.md
      docs
    Auxiliary
      tools
      support and coordination
```

### D-02 — Annotated folder tree — v2 content review

**Observed:** [D-02](diagrams/D-02.md) was checked against the scoped file inventory. Read indentation as folder containment at the recorded baseline.

```text
CC_Loto/
├── .github/                 CI workflow configuration
├── coordination/            Agent coordination context (outside product audit)
├── docs/                    Product documents and plans
│   ├── plans/               Proposed and historical plans; authority varies
│   └── audit/               This audit's only repository output
├── opt/                     Optimizer package
├── src/                     Installable product source root
│   └── dynamix/             Forecasting, entry points, webapp
├── support/                 Support governance context (outside product audit)
├── tests/                   Layered unittest files and helpers
├── tools/                   Product QA and maintenance scripts
└── root files               Thin entry shims, package manifest, runner, README
```

## Feature and validation state

| Feature | Baseline status | Evidence |
|---|---|---|
| CSV intake and checks | **Observed** in source and approved synthetic checks; real input correctness **Unknown** | `src/dynamix/data_utils.py:169-271 @ B-20261115-1345`; `evidence/E7_runtime_results.md` |
| Single and batch forecasts | **Observed** paths in source; full runs **Unknown** | `src/dynamix/entrypoints/run_cli.py:191-342 @ B-20261115-1345`; `working/E4_workflows.md` |
| Backtest and StatGrid export | **Observed** path in source; full run **Unknown** | `src/dynamix/stat.py:976-1350 @ B-20261115-1345` |
| Optimization and saved state | **Observed** path in source; full run **Unknown** | `src/dynamix/entrypoints/orchestrator.py:398-569 @ B-20261115-1345` |
| Ticket forecast and JSON | **Observed** path in source; full run **Unknown** | `src/dynamix/entrypoints/orchestrator.py:570-691 @ B-20261115-1345` |
| Checkpoint report | **Observed** path in source; full run **Unknown** | `src/dynamix/entrypoints/stat_report.py:276-351 @ B-20261115-1345` |
| Streamlit and Tk interfaces | **Observed** launch/callback paths; interactive runs **Unknown** | `src/dynamix/webapp/launch.py:20-35`, `src/dynamix/entrypoints/gui.py:669-914 @ B-20261115-1345` |

**Observed:** approved G3 v2 execution passed core-unit (**42 tests**) and state-integrity (**3 tests**). Its contract run **failed** (31 tests, one failure, one skip); its aggregate **failed** (191 tests, two failures, one error, six skips). A later approved command-scoped Git-trust **contract recheck passed** (31 tests, exit 0, no failures/errors/skips reported), without rerunning the aggregate (`evidence/G3_contract_recheck_result.md`). Four CLI help commands and nine invented-input transformation cases exited zero. The original G3 v2 wrapper exit of zero did not mean its suites passed (`evidence/E7_runtime_results.md`). **Unknown:** optional model suite and heavy model behavior; they were not run.

**Observed:** Git's dubious-ownership refusal caused the earlier contract failure; the isolated safe-directory recheck passed. The earlier aggregate also identified a source-level `sys.path.insert` contract failure and a Windows web job-log cleanup error (`evidence/E7_runtime_results.md`, `evidence/G3_contract_recheck_result.md`).

## Environment and limits

**Observed:** the audit baseline used Windows and Python 3.13.13; `pyproject.toml:5-10 @ B-20261115-1345` declares Python `>=3.11`. The approved runtime used an external temporary virtual environment and isolated output/cache paths (`working/baseline.md`, `evidence/E7_runtime_results.md`). **Observed:** `requirements.lock:10-12 @ B-20261115-1345` pinned pandas 3.0.4, and pip warned that release had been yanked; no crash was observed (`evidence/E7_runtime_results.md`).

**Unknown:** fresh installation on Python 3.11, cross-platform GUI behavior, live-data forecast quality, heavy optional models, and full end-to-end workflow outputs. **Observed:** all ten diagrams have a validated content or render status (`diagrams/diagram_register.md`). Only D-04 received a later graphical layout inspection (`working/D04_visual_pilot_result.md`). The other diagrams retain that limit.
