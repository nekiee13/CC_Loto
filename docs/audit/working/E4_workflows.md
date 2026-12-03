# E4 static workflow trace — B-20261115-1345

Status: **Partial**. The five console scripts and root shims are represented below. `evidence/entrypoint_traces.csv` records a first-hop chain for all 74 entry-point records, including 50 test `__main__` dispatches. Transitive call chains for each test entry remain open and are explicitly marked dynamic `unittest.main` dispatch. Dynamic model dispatch, Tk callbacks, Streamlit page mapping, and subprocess children are static-trace limits. Four approved CLI `--help` commands exited 0 in E7; full product workflows were not run.

| ID | Trigger and ordered call path | Input → output / persistent effects | Bad input and limit |
|---|---|---|---|
| W01 | `dynamix-cli` → `run_cli.main` → `resolve_effective_training_window` → `load_lottery_data` → `run_single_mode` or `run_batch_mode` → DynaMix/PCE/Darts model call → Markdown table (`src/dynamix/entrypoints/run_cli.py:348-374`, `:191-244`, `:250-342`) | CSV/config/flags → console predictions; loader creates output directories (`data_utils.py:323-345`). Model cache/output behavior needs deeper trace. | Invalid horizon, missing CSV or target logs and returns (`run_cli.py:358-371`); model exception logs and inserts N/A (`:203-240`). `main()` returning normally appears to yield exit 0 when invoked as a script; runtime check pending. |
| W02 | `dynamix-stat` → `stat.main` → `run_statistics` → loader → history slicing/model candidate generation → stats/checkpoint/export (`src/dynamix/stat.py:976-1350`, `:1354-1379`) | CSV/config/checkpoint → logs, stats checkpoints, optional StatGrid parts/schema/manifest; output paths created at `:977-1005`. | Export init exception logs and disables export (`:997-1010`); checkpoint save exception is logged and continued (`:640-648`). Model exceptions and resume recovery need full path review. |
| W03 | `dynamix-opt --action optimize` → `orchestrator.main` → `_run_optimize` → resolve StatGrid run → `load_statgrid_run` → `resolve_slices` → optimizer/evaluation/state/report (`src/dynamix/entrypoints/orchestrator.py:398-569`, `:693-707`) | StatGrid/config → state, diagnostics, reports under configured output dirs. | Empty grid raises (`:418-420`); invalid action raises (`:700-702`). Optimizer strategy callbacks and artifact writes need deeper trace. |
| W04 | `dynamix-opt --action forecast` → `_run_forecast` → StatGrid load/slice → engine fit → next-step candidate generation via `stat` → tickets → `forecast.json` (`orchestrator.py:570-691`, `:382-395`) | Prior StatGrid plus CSV/model configuration → tickets and JSON under state directory. | Empty grid raises (`:597-600`); downstream model failure path pending. |
| W05 | `dynamix-report --checkpoint` → `_resolve_checkpoint_path` → `_resolve_reports_dir`/`_make_report_path` → `DualWriter` → `_load_checkpoint` → report printers (`src/dynamix/entrypoints/stat_report.py:276-351`) | Checkpoint → console and text report. | Missing checkpoint prints error and returns (`:303-308`); other errors print and re-raise, stdout restored (`:319-350`). Unpickling happens after output file creation. |
| W06 | `dynamix-gui` → `webapp.launch.main` → Streamlit subprocess → `webapp.app.main` → page callback (`src/dynamix/webapp/launch.py:20-35`; `src/dynamix/webapp/app.py:478-499`) → `webapp.runner.build_command/start_job` (`runner.py:96-130`) | UI choices → child CLI jobs and log files; project state and report files displayed. | Unknown action raises (`runner.py:96-100`); child failures surface through job view, detailed UI behavior pending. Callback and child process boundaries mark trace incomplete. |
| W07 | Tk `gui.py` shim → `entrypoints.gui.main` → user callbacks including `_run_forecast_worker` (`src/dynamix/entrypoints/gui.py:669-914`, `:975-991`) | GUI controls → model runs/output folders. | Event callback dispatch cannot be exhaustively traced statically. |
| W08 | `run_tests.py` → `main` → selected unittest layer discovery/execution (`run_tests.py:1-200`) | Test selection → test results; runtime reserved for G3. Test module `__main__` records are grouped here, not product workflows. |

## D-06 sequence sketches

```mermaid
sequenceDiagram
  actor User
  participant CLI as run_cli
  participant Loader as data_utils
  participant Models as model modules
  User->>CLI: target/horizon/window
  CLI->>Loader: load_lottery_data()
  Loader-->>CLI: TS dataframe
  CLI->>Models: forecast per enabled model
  Models-->>CLI: prediction or exception
  CLI-->>User: table with value or N/A
```

```mermaid
sequenceDiagram
  actor User
  participant Stat as stat
  participant Data as data_utils
  participant Export as CandidateGridExporter
  User->>Stat: resume/export options
  Stat->>Data: load_lottery_data()
  Stat->>Export: add_rows/flush
  Stat-->>User: checkpoint and result summary
```

```mermaid
sequenceDiagram
  actor User
  participant Opt as orchestrator
  participant Grid as opt_data
  participant State as opt_state
  User->>Opt: optimize or forecast
  Opt->>Grid: load_statgrid_run/resolve_slices
  alt optimize
    Opt->>State: save_state
  else forecast
    Opt-->>User: forecast.json/tickets
  end
```

```mermaid
sequenceDiagram
  actor User
  participant Report as stat_report
  participant Checkpoint as stat.load_checkpoint
  User->>Report: checkpoint path
  Report->>Checkpoint: unpickle state
  Checkpoint-->>Report: state
  Report-->>User: console/text report
```

## State and feature inventory

Shared mutable configuration includes `C.TRAINING_WINDOW_ROUNDS`, written by CLI `_set_runtime_window` (`run_cli.py:180-185`) and read by model/stat code. The loader's `ensure_output_dirs` creates directories before input validation (`data_utils.py:323-345`). `stat` holds module constants derived from configuration, checkpoints and exporter state (`stat.py:976-1005`); optimizer persists state through atomic text writes and gzip pickle (`opt/opt_state.py:21-67`). Web jobs retain `Popen` and file handles in `Job` (`webapp/runner.py:105-130`). The source-reviewed definition/writer/reader and deletion matrix is in [state_effect_matrix.md](state_effect_matrix.md); effects inside optional libraries and dynamic callbacks remain a static limit.

`evidence/effect_sites.csv` screens 60 production call sites for file/process effects; it has false positives from DataFrame/string `.replace`/`.rename`, so the following is source-reviewed. W02 creates log, stats, report and export directories, writes checkpoint pickle and optional compressed grid parts (`stat.py:148-180`, `:335-464`, `:640-648`, `:976-1005`). W03 writes optimizer state through temporary file replacement (`opt/opt_state.py:21-67`); W04 writes forecast JSON (`orchestrator.py:382-395`). W05 writes a text report (`stat_report.py:310-350`). W06 writes job logs and starts a subprocess (`webapp/runner.py:113-130`). Tk W07 has an explicitly confirmed cache-clear callback before recursive removal (`entrypoints/gui.py:620-643`); no such action is proposed for runtime audit. Web data entry atomically replaces its selected CSV and removes only its temporary file on failure (`webapp/data_io.py:133-151`). These call sites are not a complete deletion proof for dynamic libraries.

| Feature | Workflow | Static status | Test mapping |
|---|---|---|---|
| CSV ingest and validation | W01, W02 | Present (static) | `evidence/module_test_map.csv` data_utils rows; assertion quality open |
| Single/batch forecast | W01 | Present (static), optional Darts partial by environment | run_cli/model rows in module test map |
| Statistical backtest / StatGrid export | W02 | Present (static), exporter may disable on error | stat/candidate_grid rows |
| Optimization and saved state | W03 | Present (static) | opt rows |
| Ticket forecast | W04 | Present (static) | orchestrator/opt rows |
| Checkpoint text report | W05 | Present (static) | no direct static test mapping for `stat_report`; dynamic coverage unknown |
| Streamlit and Tk controls | W06, W07 | Present (static), runtime unknown | webapp/gui rows |

`evidence/exception_handlers.csv` locates **233** broad catches and **69** handlers whose body consists only of `pass`/`continue` (AST count across all 110 allowlisted files, including tests/tools; nested handlers included). Examples needing review: `data_utils.py:169-170`, `:175-178`, `:191-194`; `run_cli.py:182-185`; `stat.py:1007-1010`. Counts are hygiene indicators, not confirmed defects. Full bad-input classification and hidden-error review remain open.
