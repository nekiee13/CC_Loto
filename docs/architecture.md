# Architecture

DynaMix Lottery Forecasting System: a three-stage pipeline that forecasts 7 positional
lottery series (`TS_1`..`TS_7`) per draw, backtests those forecasts into a "candidate
grid", then runs a portfolio optimizer over the grid to select up to 5 tickets per draw.
The installable Python package is defined in `pyproject.toml`; runtime dependencies are
declared there and in `requirements.txt`, with pinned versions in `requirements.lock`.
Install with `python -m pip install -e .`. The repo-root `*.py` entrypoints are thin
shims over implementations in `src/dynamix/` (see [AS-IS.md](AS-IS.md) / the progress notes).

The default input is `DATA.csv` at the repo root (`Date,TS_1..TS_7`, one row per draw
event). `DYNAMIX_DATA_FILE` can override that path.

The current game model treats `TS_1..TS_5` as five distinct main balls from
1–50 in ascending order, and `TS_6..TS_7` as two distinct stars from 1–12 in
ascending order. Values can repeat across pools. On 13 December 2026 both
pools were strictly increasing in all 613 committed draws at `f1235f3`. Historical
star-pool eligibility requires independent evidence of the rules in effect.

## Package layout

The project retains `dynamix` as a namespace package under `src/` and `opt` as a
regular package at the repository root. Setuptools discovers both with
`where = ["src", "."]` and `include = ["dynamix*", "opt*"]` in `pyproject.toml`.

The forecasting and packaged entry-point implementations follow the `src/dynamix/`
layout, while repository source checks and tooling already use the root `opt/`
location. Setuptools installs both package roots. Retaining these locations avoids
a filesystem migration and preserves the established paths, `dynamix.*` and `opt.*`
imports, and five console entry points. Editable installation and the existing CI
exercise this mixed layout.

## Stages

1. **Forecasting** — `src/dynamix/` package, driven by `run_cli.py` (CLI) or `gui.py` (Tkinter).
   Produces numeric next-step forecasts per series from several model families:
   - `dynamix_core.py` — DynaMix zero-shot ALRNN/LSTM/GRU loaded from a HuggingFace model
     (optional; degrades gracefully if the `dynamix` model package or repo isn't present).
   - `pce_narx.py` — sparse PCE-NARX (polynomial chaos, Lasso-CV); always available.
   - `darts_core.py` — Darts deep models (GRU/LSTM/TCN/NBEATS/Transformer/TFT). Optional
     dependency boundary: import failure disables Darts, it does not crash callers.
   - `data_utils.py` (load/clean/format), `plotting.py`, `constants.py`.

2. **Backtest + StatGrid export** — `dynamix.stat` (`src/dynamix/stat.py`; root `stat.py` is a
   shim). Rolling-origin backtest using
   `ProcessPoolExecutor`. For every step it exports a candidate grid row per
   (TS position × model × rounding mode) with `pred, rounded, true, hit, abs_err`, written
   as append-only gzip CSV shards under `Output/Reports/Exports/StatGrid/<run_id>/`.
   Resumable via pickle checkpoints under `Output/Stats/*.pkl`. `stat_report.py` prints a
   report from a checkpoint.

3. **Optimization** — `opt/` package, driven by `orchestrator.py`. Loads a StatGrid run,
   slices it into TRAIN/EVAL (leakage-safe), fits `ConditionalProbEngine`
   (`opt_engine.py`, calibrated logistic regression) on TRAIN truth-frequency tables
   (`opt_features.py`), then runs portfolio strategies (`opt_strategies.py`:
   greedy / MILP / bandit / evolutionary) to pick tickets maximizing expected payout.
   Writes diagnostics + calibration (`opt_diagnostics.py`, `opt_calibration.py`) and state
   (`opt_state.py`) under `Output/Reports/Optimization/`. The `--action forecast` path
   skips backtesting and generates next-step tickets from the configured data file.

## Data flow

Configured data file (default `DATA.csv`) → `stat.py` → `StatGrid/<run_id>/` →
`orchestrator.py` → tickets + `forecast.json` / diagnostics.
