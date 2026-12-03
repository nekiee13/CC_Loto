# Architecture and functional analysis — E9 review version

How to read this: **Observed** marks current file or approved run evidence. **Inferred** marks analysis groupings or unexecuted behavior. **Unknown** marks an unverified path. Baseline **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`; see [baseline](working/baseline.md) and [glossary](glossary.md#shared-glossary). The owner accepted this audit document at G4 with [stated limits](working/G4_owner_decision.md); it does not replace `docs/architecture.md`. Diagram sources D-03 through D-09 are under `docs/audit/diagrams/`. D-04 received a graphical layout inspection; the others retain that limit.

## Context and boundaries

**Observed:** package commands read historical CSV and produce console tables, StatGrid files, checkpoints, optimizer state, ticket JSON, reports, or local GUI jobs. Sources: `pyproject.toml:32-39`, `src/dynamix/data_utils.py:300-333`, `src/dynamix/stat.py:400-464`, `src/dynamix/entrypoints/orchestrator.py:382-395 @ B-20261115-1345`. Optional model imports, CUDA queries, and a local Streamlit child process are outside interfaces (`working/external_interfaces.md`). **Unknown:** this repository does not establish the network/download behavior of optional dependencies.

D-03 is the context flowchart (`diagrams/D-03.md`): read its arrows as source-reviewed interface directions, not a claim that full workflows ran.

## Components and dependency view

**Inferred:** the 110 indexed Python modules fit eight analysis components, with counts and roles from `evidence/module_graph_nodes.csv` and `working/components.md @ B-20261115-1345`:

| Component | Modules | Role and main links |
|---|---:|---|
| Forecast/data core | 8 | Loads input, owns constants and model/candidate helpers; called by entry points and backtest. |
| Backtest and StatGrid | 1 | `dynamix.stat` builds rolling statistics, checkpoint, and grid exports; feeds optimizer artifacts. |
| Application entry points | 5 | Dispatches CLI/GUI actions into core, backtest, optimizer, and reports. |
| Optimizer | 9 | Root `opt` package loads grids, evaluates strategies, writes state and diagnostics. |
| Webapp | 10 | Streamlit pages, data entry, results, child-job runner. |
| Root shims and runner | 7 | Thin compatibility dispatch and native unittest discovery. |
| Verification | 66 | Test modules/helpers outside the product box. |
| Auxiliary tools | 4 | QA, Darts diagnostic, maintenance installer, StatGrid merge. |

The [component inventory](working/components.md) defines each group's job and boundary. [Module nodes](evidence/module_graph_nodes.csv) list group membership; [module edges](evidence/module_edges.csv) list direct imports. These inventories support the overview table.

**Observed:** the static graph has 217 direct internal import sites and zero import cycles (`evidence/module_edges.csv`, `working/E3_summary.md @ B-20261115-1345`). D-04 maps components and D-05 selects modules (`diagrams/D-04.md`, `D-05.md`). Their 13 and 10 arrows match graph rows (`diagrams/diagram_register.md`). Dynamic imports, callbacks, and child processes are outside these import edges.

## User workflows

**Inferred from static call paths:**

- W01 forecast: `run_cli` → loader → optional model → console table.
- W02 backtest: `stat` → loader/model steps → checkpoint and StatGrid.
- W03 optimization: `orchestrator` → grid reader/slices → strategies and state.
- W04 ticket forecast: the same orchestrator → next-step tickets and JSON.
- W05 report: checkpoint → text report.
- W06 Streamlit: child CLI jobs → logs and results.
- W07 Tk: callbacks → forecast worker.

Ordered paths, bad-input handling, and source references are in `working/E4_workflows.md`. D-06 has seven rendered sequence diagrams; D-09 maps entry points (`diagrams/D-06.md`, `D-09.md`). Four CLI help commands exited zero in E7. None of W01–W07 ran end to end (`evidence/E7_runtime_results.md`).

## Data flow and model

**Observed:** default event mode uses row order identity (`src/dynamix/constants.py:114-129 @ B-20261115-1345`). `Date` and seven TS columns feed model/backtest paths (`src/dynamix/data_utils.py:169-271 @ B-20261115-1345`). Candidate rows contain step, series, model, rounding, prediction, truth, and labels (`src/dynamix/candidate_grid.py:294-316`, `src/dynamix/stat.py:335-464 @ B-20261115-1345`). The grid is saved before W03/W04 reads it (`opt/opt_data.py:76-143 @ B-20261115-1345`). D-07 shows data flow; D-08 shows the class/data model (`diagrams/D-07.md`, `D-08.md`). The class inventory lists 21 top-level product/auxiliary classes; 16 declare fields (`evidence/data_model.csv`).

**Observed under invented input:** the loader removed an invalid date row and an all-invalid series row. The optimizer grid reader changed a malformed integer field to zero (`evidence/E7_runtime_results.md`, S02/S05/S07). Their requirement impact is open (F-005 to F-007). No `DATA.csv` contents were inspected or copied.

## State, errors, and runtime effects

**Observed:** environment overrides select input, output, and model-cache paths before import (`src/dynamix/constants.py:73-87 @ B-20261115-1345`). `C.TRAINING_WINDOW_ROUNDS` is mutable from CLI while `stat` copies an initial value at import; process/import order can matter (`working/state_effect_matrix.md`). Checkpoints, StatGrid, optimizer state, and forecast JSON have prior-artifact dependencies, while web jobs retain a `Popen` plus log handle. The state/effect matrix records definition, writer, reader, and deletion paths without claiming exhaustive library effects.

**Observed:** the static exception inventory counted 233 broad catches and 69 pass/continue-only bodies across 110 Python files (`evidence/exception_handlers.csv`). Tests and tools are included. These are screening counts, not defects. **Observed:** the aggregate had two failures and one Windows webapp cleanup error (`evidence/E7_runtime_results.md`). One failure was the `sys.path.insert` guard. The other came from Git ownership and passed a scoped recheck. Finding assessment is in `Notes.md`.

## Design choices and limits

**Observed:** the package has root shims, layered `unittest`, event identity, Tk and Streamlit interfaces, and a root `opt` package. Optimizer state writes are atomic (`working/design_choices.md` with current-file references). **Inferred:** optional models should fail soft, and outputs are grouped by run. **Unknown:** full callback and optional-library behavior, complete runtime effects, and cross-platform parity. No end-to-end domain result was collected.

## Source-backed visual set

D-03 through D-09 are embedded below from the validated audit diagram files. The [D-04 editorial pilot](diagrams/pilots/D-04-editorial.html) is an optional presentation view.

### D-03 — System context — v2 content review

Source: [D-03](diagrams/D-03.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: a user starts forecast, backtest, optimizer, or GUI workflows using historical draw
input; the system may write run outputs and use optional model/hardware surfaces. Sources:
`working/external_interfaces.md`, `evidence/entry_points.csv`, and current files at
`B-20261115-1345`.

```mermaid
flowchart LR
  U[User] -->|starts CLI or GUI| S[CC_Loto application]
  I[Historical draw CSV] -->|read| S
  S -->|writes run artifacts| O[Output directory]
  S -->|optional imports| M[External model source]
  S -->|optional device query| G[CUDA-capable GPU]
  S -->|launches| B[Local Streamlit server and browser]
```

The CSV node describes an input interface, not the contents of `DATA.csv`. Network/download
behavior of optional dependencies is Unknown. SVG rendering passed on 2026-11-16.

Change from v1 draft: Mapped every node to a current source inventory row and kept external interfaces explicit. SVG rendering passed.

### D-04 — Components and direct import links — v2 content review

Source: [D-04](diagrams/D-04.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: root shims reach package entry points, which depend on forecast/data core, backtest,
and optimizer modules. Webapp modules depend on the forecast/data core. Every arrow represents
at least one direct internal import in `evidence/module_edges.csv` at `B-20261115-1345`.
Subprocess/runtime links are outside this import diagram.

```mermaid
flowchart LR
  subgraph Product
    R[Root shims]
    E[Application entry points]
    C[Forecast and data core]
    B[Backtest and StatGrid]
    O[Optimizer]
    W[Webapp]
  end
  T[Verification tests] -->|imports| E
  T -->|imports| C
  T -->|imports| B
  T -->|imports| O
  T -->|imports| W
  R -->|imports| E
  R -->|imports| B
  R -->|imports| W
  E -->|imports| C
  E -->|imports| B
  E -->|imports| O
  B -->|imports| C
  W -->|imports| C
```

Legend: boxes are inferred components; arrows are static import directions, not runtime data
flow. Tool and governance modules are omitted from the product view. SVG rendering passed
on 2026-11-16; content arrows are checked against the component-pair counts in
`working/components.md` and the raw edge list.

Change from v1 draft: Rechecked all 13 displayed import arrows, including the node-declaration arrow missed by the first checker. SVG rendering passed.

### D-05 — Selected module imports by component — v2 content review

Source: [D-05](diagrams/D-05.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: the full 110-module graph is in `evidence/module_edges.csv`; this readable view shows
selected direct imports that carry the main CLI/backtest/optimizer path. Every arrow is a raw
edge at `B-20261115-1345`.

```mermaid
flowchart LR
  subgraph Root
    RC[run_cli.py]
    RS[stat.py]
    RO[orchestrator.py]
  end
  subgraph Entrypoints
    EC[dynamix.entrypoints.run_cli]
    EO[dynamix.entrypoints.orchestrator]
  end
  subgraph Core
    DU[dynamix.data_utils]
    CO[dynamix.constants]
    CG[dynamix.candidate_grid]
  end
  subgraph Backtest
    ST[dynamix.stat]
  end
  subgraph Optimizer
    OC[opt.opt_config]
    OE[opt.opt_engine]
    OF[opt.opt_features]
  end
  RC --> EC
  RS --> ST
  RO --> EO
  EC --> DU
  DU --> CO
  ST --> CG
  CG --> CO
  EO --> OC
  OE --> OC
  OE --> OF
```

Legend: arrows point from importer to imported module. This is a selection, not the complete
graph. SVG rendering passed on 2026-11-16; full graph export is `../evidence/module_graph.dot`.

Change from v1 draft: Rechecked all 10 selected import arrows and linked the completed 110-node DOT export. SVG rendering passed.

### D-06 — Seven user workflow sequences — v3 render correction

Source: [D-06](diagrams/D-06.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: each of W01–W07 crosses a small set of modules or artifacts; dynamic callbacks and optional models are summarized. Source: `working/E4_workflows.md` and current code at B-20261115-1345. These are **static traces**, not end-to-end runtime results. Overview: D-03 context and D-04 components.

Change from v1 draft: split three grouped sketches into one sequence per user-startable workflow; added the prior-artifact and UI child-process boundaries.
Change from v2: renamed the W03/W04 participant ID `Opt` to `Orch` because Mermaid 12.2.0 parses `opt` as a reserved sequence keyword. All seven SVG renders passed by 2026-11-16.

### W01 — CLI forecast

```mermaid
sequenceDiagram
  actor User
  participant CLI as run_cli
  participant Data as data_utils
  participant Models as forecast models
  User->>CLI: target, horizon, window
  CLI->>Data: load_lottery_data()
  Data-->>CLI: cleaned TS history
  CLI->>Models: forecast enabled models
  Models-->>CLI: value or model error
  CLI-->>User: prediction table or N/A
```

### W02 — backtest and StatGrid export

```mermaid
sequenceDiagram
  actor User
  participant Stat as dynamix.stat
  participant Data as data_utils
  participant Grid as CandidateGridExporter
  User->>Stat: resume and export options
  Stat->>Data: load_lottery_data()
  Data-->>Stat: history
  Stat->>Stat: rolling origin evaluation
  Stat->>Grid: add rows and flush
  Stat-->>User: checkpoint and summary
```

### W03 — optimize a prior grid

```mermaid
sequenceDiagram
  actor User
  participant Orch as orchestrator
  participant Grid as opt_data
  participant Engine as opt_engine and strategies
  participant State as opt_state
  participant Diag as opt_diagnostics
  User->>Orch: optimize, run id, strategy
  Orch->>Grid: load prior StatGrid and slices
  Grid-->>Orch: candidate rows
  Orch->>Engine: fit and evaluate portfolio
  Engine-->>Orch: selected results
  Orch->>State: save state
  Orch->>Diag: write diagnostics
  Orch-->>User: result summary
```

### W04 — forecast tickets from a prior grid

```mermaid
sequenceDiagram
  actor User
  participant Orch as orchestrator
  participant Grid as opt_data
  participant Engine as optimizer and next step models
  participant JSON as forecast.json
  User->>Orch: forecast, run id
  Orch->>Grid: load prior StatGrid and slices
  Grid-->>Orch: training and evaluation rows
  Orch->>Engine: fit and create next step tickets
  Engine-->>Orch: ticket portfolio
  Orch->>JSON: write forecast record
  Orch-->>User: tickets and output path
```

### W05 — checkpoint report

```mermaid
sequenceDiagram
  actor User
  participant Report as stat_report
  participant Checkpoint as stat.load_checkpoint
  participant File as text report
  User->>Report: checkpoint path
  Report->>Checkpoint: load prior state
  Checkpoint-->>Report: state or error
  Report->>File: write report
  Report-->>User: console report
```

### W06 — Streamlit web job

```mermaid
sequenceDiagram
  actor User
  participant Web as webapp.app
  participant Runner as webapp.runner
  participant Child as CLI child process
  participant Log as job log
  User->>Web: choose action and start
  Web->>Runner: build command and start job
  Runner->>Child: spawn argv
  Child->>Log: write output
  Runner-->>Web: process and log handle
  Web-->>User: progress and results
```

### W07 — Tk forecast

```mermaid
sequenceDiagram
  actor User
  participant GUI as entrypoints.gui
  participant Worker as forecast worker
  participant Model as forecast models
  User->>GUI: select inputs and Run
  GUI->>Worker: start forecast callback
  Worker->>Model: forecast selected series
  Model-->>Worker: results or error
  Worker-->>GUI: result state
  GUI-->>User: display or error
```

Legend: actors start workflows; participants are modules or persisted artifacts; solid arrows are major calls/writes and dashed arrows are returns or displayed results. W03–W05 require prior artifacts. The UI/process boundaries in W06/W07 remain static-trace limits.

### D-07 — Data flow and coercion points — v2 content review

Source: [D-07](diagrams/D-07.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: data can be dropped or coerced at CSV intake and again when a saved StatGrid is loaded. Source: `working/E5_data_integrity.md`, `src/dynamix/data_utils.py:323-387`, `opt/opt_data.py:76-143`, `src/dynamix/candidate_grid.py:273-339` at B-20261115-1345.

```mermaid
flowchart LR
  CSV[CSV input] --> Parse[Date parse and sort]
  Parse --> Select[TS column selection]
  Select --> Numeric[Numeric coercion and row drops]
  Numeric --> Model[Forecast models]
  Numeric --> Stat[Stat backtest]
  Stat --> Candidate[Candidate rounding and hits]
  Candidate --> Grid[StatGrid parts]
  Grid --> Load[Grid load and integer coercion]
  Load --> Slice[Training and evaluation slices]
  Slice --> Opt[Optimization report and state]
  Slice --> Ticket[Ticket forecast JSON]
  Stat --> CP[Pickle checkpoint]
  CP --> Report[Text report]
```

Legend: boxes are transformations or persisted artifacts; arrows carry records or derived data. This view omits individual TS columns for readability. The 9 approved synthetic cases verified selected loader and grid behavior, not full workflow correctness.

Change from v1 draft: Mapped all 14 transformation/artifact nodes to current source; retained observed coercion points. SVG rendering passed on 2026-11-16.

### D-08 — Data model — v2 content review

Source: [D-08](diagrams/D-08.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: optimizer configuration and history tables feed a probability engine, which creates
fit and shortlist records; strategies return a result record. Source:
`working/data_model.md` and `evidence/data_model.csv` at `B-20261115-1345`.

```mermaid
classDiagram
  class OptConfig {
    +str action
    +str slice_mode
    +int max_tickets_per_draw
    +int hit_threshold
    +int seed
  }
  class TruthHistoryTables {
    +int n_steps
    +List steps_ordered
  }
  class ConditionalProbEngine {
    +fit_on_train()
    +build_shortlists_for_step()
  }
  class EngineFitInfo {
    +int n_train_rows
    +List features
  }
  class TSShortlistItem {
    +int value
    +float p_hit
  }
  class StrategyResult {
    +Dict state
    +Dict summary
  }
  OptConfig --> ConditionalProbEngine : configures
  TruthHistoryTables --> ConditionalProbEngine : supplies history features
  ConditionalProbEngine --> EngineFitInfo : records fit
  ConditionalProbEngine --> TSShortlistItem : creates shortlist
```

SVG rendering passed on 2026-11-16. The four displayed
class relationships are supported by `opt/opt_engine.py:104,184,239-344 @ B-20261115-1345`.
Optimizer strategy functions also take `OptConfig` and return `StrategyResult`
(`opt/opt_strategies.py:343-350,438 @ B-20261115-1345`), but that function-level relationship
is intentionally left outside this class diagram.

Change from v1 draft: Checked class names and selected fields against the E3 class inventory. SVG rendering passed.

### D-09 — Entry points and major reached modules — v2 content review

Source: [D-09](diagrams/D-09.md). Read arrows and labels as static, source-reviewed relationships; the diagram does not prove a completed runtime workflow.

Message: user entry points converge on shared data, backtest, optimizer, and report modules. Arrows represent a statically traced workflow path, not necessarily a direct import. Source: `working/E4_workflows.md`, `evidence/entry_points.csv`, `evidence/module_edges.csv` at B-20261115-1345. Tk callbacks and Streamlit child processes limit complete static reachability.

```mermaid
flowchart LR
  CLI[dynamix-cli] --> RC[dynamix.entrypoints.run_cli]
  RC --> DU[dynamix.data_utils]
  RC --> Models[forecast model modules]
  STAT[dynamix-stat] --> S[dynamix.stat]
  S --> DU
  S --> CG[dynamix.candidate_grid]
  OPT[dynamix-opt] --> O[dynamix.entrypoints.orchestrator]
  O --> OD[opt.opt_data]
  O --> OS[opt.opt_state]
  O --> CG
  REPORT[dynamix-report] --> SR[dynamix.entrypoints.stat_report]
  SR --> S
  GUI[dynamix-gui] --> WL[dynamix.webapp.launch]
  WL --> WA[dynamix.webapp.app]
  WA --> WR[dynamix.webapp.runner]
  WR --> RC
  WR --> S
  WR --> O
```

Legend: boxes are entry points or modules; arrows are dispatch or reachable workflow calls. The `forecast model modules` grouping expands to DynaMix, PCE, and optional Darts; it is not a literal module name.

Change from v1 draft: Mapped all 17 entry/module nodes to current source and kept dynamic reachability qualified. SVG rendering passed on 2026-11-16.
