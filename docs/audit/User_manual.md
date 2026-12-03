# User manual — E9 review version

How to read this: every command is marked **verified in T7** or **not verified**. “Verified in T7” covers only the stated help or test operation. It ran on isolated Windows Python 3.13 with invented data. A full forecast was not verified. Baseline **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`. Terms use the shared [glossary](glossary.md#shared-glossary). The owner [accepted this bounded audit manual](working/G4_owner_decision.md) at G4; it does not replace the current product manual.

## Install and input

Use Python `>=3.11` per `pyproject.toml:5-10 @ B-20261115-1345`. The product README recommends an editable install. **Not verified:** `python -m pip install -e .` on a clean user environment. T7 installed `requirements.lock` in an external virtual environment, then invoked package modules from the repository (`evidence/E7_runtime_results.md`). Optional extras in `pyproject.toml:21-29` are `milp`, `models`, and `gui`; their full installed workflows were **not verified**. The native test runner is `python run_tests.py`, not pytest (`run_tests.py:29-53 @ B-20261115-1345`).

The documented input format is a CSV with `Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7` (`README.md:34-43 @ B-20261115-1345`). The default is repository-root `DATA.csv`; `DYNAMIX_DATA_FILE` can point elsewhere (`src/dynamix/constants.py:73-75 @ B-20261115-1345`). The audit did not inspect or reproduce tracked data rows. In invented-input checks, the loader removed rows with invalid dates or all-invalid series. See F-005/F-006 in `Notes.md` before interpreting a changed row count.

## W01: forecast one or all series

**Not verified full run:** `python run_cli.py --target TS_1 --horizon 5`; **not verified full run:** `python run_cli.py` for all series. Both commands are documented in `README.md:53-58 @ B-20261115-1345`; `src/dynamix/entrypoints/run_cli.py:191-342 @ B-20261115-1345` shows target/batch paths. **Verified in T7:** `python -m dynamix.entrypoints.run_cli --help` exited 0. Input is the selected CSV plus target/horizon/window settings; output is a console prediction table, with unavailable models shown as N/A on exceptions. Numerical predictions and model availability were not verified.

## W02: backtest and export a StatGrid

**Not verified full run:** `python stat.py --statgrid-export incremental` and **not verified full run:** `python stat.py --resume latest --statgrid-export full` (`README.md:60-64 @ B-20261115-1345`). **Verified in T7:** `python -m dynamix.stat --help` exited 0. The source creates stats/checkpoint and optional StatGrid export paths under the configured output root (`src/dynamix/stat.py:335-464,976-1005 @ B-20261115-1345`). A later optimizer action needs a prior compatible StatGrid run; no full backtest output was audited.

## W03: optimize a prior grid

**Not verified full run:** `python orchestrator.py --action optimize --run-id latest --optimizer all` (`README.md:66-68 @ B-20261115-1345`). **Verified in T7:** `python -m dynamix.entrypoints.orchestrator --help` exited 0. Input is a prior StatGrid run; output includes optimizer state and diagnostics (`src/dynamix/entrypoints/orchestrator.py:398-569 @ B-20261115-1345`). `all` excludes expensive `evo`, which is selected explicitly (`opt/opt_config.py:261 @ B-20261115-1345`). Malformed grid integer values may become zero (F-007).

## W04: forecast tickets from a grid

**Not verified full run:** `python orchestrator.py --action forecast --run-id latest` (`README.md:68 @ B-20261115-1345`). Input is a prior grid plus current history/model settings. The source writes tickets and `forecast.json` under configured state output (`src/dynamix/entrypoints/orchestrator.py:570-691,382-395 @ B-20261115-1345`). The shared optimizer help command was verified, but no ticket result was audited.

## W05: read a checkpoint report

**Not verified full run:** `python stat_report.py --checkpoint latest` (`README.md:64 @ B-20261115-1345`). **Verified in T7:** `python -m dynamix.entrypoints.stat_report --help` exited 0. The source reads a prior checkpoint and writes console/text report output (`src/dynamix/entrypoints/stat_report.py:276-351 @ B-20261115-1345`). Supply only a checkpoint you trust: the loader uses pickle (`src/dynamix/stat.py:651-662 @ B-20261115-1345`). The project's trust contract is open (F-008 candidate).

## W06: Streamlit web interface

**Not verified:** `python -m pip install -e ".[gui]"` and **not verified:** `dynamix-gui`. The README describes the GUI loop at `README.md:74-87 @ B-20261115-1345`; `src/dynamix/webapp/launch.py:20-37 @ B-20261115-1345` starts a local Streamlit child. Pages can launch CLI jobs and show logs/results. The approved aggregate found a Windows job-log cleanup error after child completion (F-012), so a clean web session is not established.

## W07: Tk interface

**Not verified:** `python gui.py`. The Tk entry point and callbacks are in `src/dynamix/entrypoints/gui.py:543-914,975-991 @ B-20261115-1345`. It offers a model-cache clear action that removes and recreates the configured cache after user confirmation (`:620-643`); the audit did not invoke it. Required `tkinter` availability depends on the Python installation (`pyproject.toml:27-29 @ B-20261115-1345`).

## Settings and output

`DYNAMIX_DATA_FILE`, `DYNAMIX_OUTPUT_DIR`, and `DYNAMIX_MODEL_CACHE_DIR` are read before constants are imported (`src/dynamix/constants.py:73-87 @ B-20261115-1345`). The default output root is `Output/`; product runs may write checkpoints, StatGrid parts, optimizer state, reports, plots, and `forecast.json` (`working/state_effect_matrix.md`). `INDEX_MODE` defaults to event order, so duplicate dates can represent distinct events (`src/dynamix/constants.py:114-129 @ B-20261115-1345`). CLI `--window`/`--no-window` and `--horizon` affect forecast history and steps (`src/dynamix/entrypoints/run_cli.py:348-374 @ B-20261115-1345`). Optimizer `--run-id`, `--slice-mode`, `--train-frac`, `--max-tickets`, and `--hit-threshold` select run/split/portfolio behavior (`opt/opt_config.py:253-291 @ B-20261115-1345`). The full 171-setting inventory is `evidence/settings.csv`; many effects remain inferred and are not presented as operator-safe recipes here.

### Operator-adjustable controls

The controls below are present in the source at the baseline. Only the `--help` commands and
invented-input cases named above were exercised in T7; changed production settings were not
validated as operator recipes. The full [setting inventory](evidence/settings.csv) includes
171 constants, defaults, and preliminary effects, many of which are internal values rather
than user controls.

| Surface | Operator controls and effect |
|---|---|
| Environment | `DYNAMIX_DATA_FILE` selects the input CSV; `DYNAMIX_OUTPUT_DIR` selects the output root; `DYNAMIX_MODEL_CACHE_DIR` selects model cache storage. Set before importing/running the application. |
| Forecast CLI | `--target` chooses one TS position or omission runs batch; `--horizon` sets future steps; `--window` uses recent rows; `--no-window` forces full history. |
| Backtest CLI | `--resume` chooses a checkpoint; `--statgrid-export` chooses none/incremental/full; `--statgrid-dedupe` stores distinct candidate values for later re-expansion. |
| Report CLI | `--checkpoint` selects saved state; `--show-multihit`, `--max-per-hit`, and `--max-multihit-candidates` change report detail. |
| Optimizer action and provenance | `--action` chooses optimize/forecast; `--run-id` chooses the input StatGrid; `--optimizer` chooses all/greedy/milp/bandit/evo; `--resume` and `--opt-run-id` select prior/new optimizer state. |
| Optimizer slice and portfolio | `--slice-mode`, `--train-frac`, `--train-end-step`, `--eval-start-step`, and `--eval-end-step` choose train/evaluation rows; `--max-tickets`, `--enforce-exact-k`, `--max-overlap-k`, `--shortlist-m`, `--beam`, and `--hit-threshold` change selection limits. |
| Optimizer calibration and search | `--abs-err-bins`, `--rank-bins`, `--freq-bins`, `--gap-bins`, `--cooc`, `--pair-weight`, `--triple-weight`, `--evo-generations`, `--evo-pop-size`, and `--seed` change scoring/search behavior. |
| Optimizer reporting | `--progress-every`, `--no-eta`, and `--quiet` change console progress without changing the requested action. |

`INDEX_MODE` and `TRAINING_WINDOW_ROUNDS` are source constants, not documented command-line
settings; changing source configuration is outside this beginner manual. See
`src/dynamix/constants.py:114-129,323-334` and `opt/opt_config.py:244-328` at the baseline.

## Troubleshooting observed in T7

| Message or symptom | Cause and state |
|---|---|
| `detected dubious ownership` from Git inside contract test | Git refused `git ls-files` in the earlier subprocess; the approved command-scoped contract recheck **passed** 31 tests. The earlier failed run remains recorded. |
| `sys.path.insert` integration assertion | Two current core-source statements violate that native test; aggregate **failed**. |
| Windows `WinError 32` on `job.log` cleanup | Completed web job retained a log handle; aggregate **errored**. |
| PyTorch, chaospy, or Darts unavailable | Optional model branches were skipped/warned in T7, not verified as working. |
| pandas 3.0.4 yanked warning | Pinned install succeeded but pip warned of reported datetime-related segfaults; no crash observed. |

All T7 outcomes and counts are in `evidence/E7_runtime_results.md`. Commands above marked “not verified” were copied from current product docs/manifests and statically checked; they were not run by this audit.
