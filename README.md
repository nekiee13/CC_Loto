# DynaMix Lottery Forecasting System

A three-stage pipeline that forecasts 7 positional lottery series (`TS_1`..`TS_7`) per draw,
backtests those forecasts into a "candidate grid", then runs a portfolio optimizer over the
grid to select up to 5 tickets per draw.

```
DATA.csv ──▶ stat.py ──▶ StatGrid/<run_id>/ ──▶ orchestrator.py ──▶ tickets + diagnostics
 (input)     (backtest)   (candidate grid)       (optimize/forecast)
```

See [docs/architecture.md](docs/architecture.md) for the full module-by-module breakdown.
The [documentation index](docs/INDEX.md) lists the project's guides, decisions, plans and audit records.
Support and coordination: [support system](support/README.md).

## Requirements & install

Pure Python. Install the package (editable) to make `dynamix`/`opt` importable — this replaces
the old per-file `sys.path` bootstrapping:

```bash
python -m venv .venv && . .venv/bin/activate    # Python 3.11/3.12 recommended
pip install -e .            # core; or: pip install -e .[milp]   (adds pulp MILP backend)
```

Dependency surface:

- **Core:** `pandas`, `numpy`, `scipy`, `scikit-learn`, `plotly`
- **Optional extras (fail-soft, disables a feature if missing):** `models` adds `torch`,
  `darts[torch]` for the six Darts neural models, `chaospy` (PCE), and the Python
  libraries needed by DynaMix. DynaMix also needs its external source and Hugging Face
  model files. `milp` adds `pulp`.
  The Tkinter GUI needs `tkinter` (system `python3-tk` on Linux); the Streamlit GUI
  needs the `gui` extra. See the [installation guide](docs/installation_guide.md).

## Try it without real data

With the base package installed, open a fresh PowerShell session using that Python.
The commands below create a new temporary directory for each run. Close this session
after the demo so its environment settings apply only to the demo.

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ("dynamix-demo-" + [guid]::NewGuid()))
Set-Location $demo.FullName
$env:DYNAMIX_DATA_FILE = Join-Path $demo.FullName "demo.csv"
$env:DYNAMIX_OUTPUT_DIR = Join-Path $demo.FullName "Output"
$env:DYNAMIX_MODEL_CACHE_DIR = Join-Path $demo.FullName "cache"
$env:DYNAMIX_MODELS = "naive"
$env:DYNAMIX_NAIVE_SEED = "42"
python -m dynamix.demo --output demo.csv --draws 200 --seed 42
python -m dynamix.entrypoints.run_cli --horizon 1
python -m dynamix.stat --warmup 194 --workers 1
$grid = Get-ChildItem Output/Reports/Exports/StatGrid -Directory
python -m dynamix.entrypoints.orchestrator --run-id $grid.Name --optimizer greedy --slice-mode index --train-end-step 197 --eval-start-step 198 --eval-end-step 199 --max-tickets 1 --shortlist-m 2 --beam 8 --baseline-seeds 3 --resume none
Get-Item demo.csv, $grid.FullName, Output/Reports/Optimization/summary_current.json | Select-Object -ExpandProperty FullName
```

The generator samples five distinct main numbers and two distinct stars uniformly per
draw, sorts each pool, and writes 200 dated rows. It refuses to overwrite an existing
file. Stage 1 prints the forecast after draw 200. Stage 2 independently forecasts six
historical draws at zero-based indices 194 through 199, using only earlier draws.
Stage 3 fits on 194 through 197 and scores 198 and 199. Compare greedy and the naive-only greedy control (`naive_greedy`) in the scoreboard in
`Output/Reports/Optimization/summary_current.json`.

`python -m dynamix.entrypoints.run_cli --list-models` lists the model names.
`DYNAMIX_MODELS=naive` selects both naive models, even with other families installed.
Use `naive-last` or `naive-freq` for one model, or `mixed` to include naive alongside
the ordinary families. The default `legacy` selects the original eight models. Health JSON lists the naive
models under `built_in_models`. Its forecast capability and deep probes describe the
optional model families.
Persistence repeats the last value of each series. Frequency samples with replacement
from the observations for that series in the effective history window, once per horizon
step. Repeated observations have proportionally greater probability. The seed, series
name and ordered window determine its random stream.

## Input data

A single file `DATA.csv` at the repo root, one row per draw event. Synthetic format example:

```
Date,TS_1,TS_2,TS_3,TS_4,TS_5,TS_6,TS_7
01/01/2030,2,9,16,23,30,3,8
...
```

Each row is treated as one event (`INDEX_MODE = "event"`): order is identity, dates are
metadata, and duplicate dates are allowed. You update `DATA.csv` over time as new draws occur.

**Data policy:** `DATA.csv` is tracked in git as the canonical reference draw history — it is
public lottery-draw results (no secrets or personal data), so it ships with the repo and is
updated in place. It is the single required input; the test suite and pipeline assume it exists
at the repo root. Point elsewhere with the `DYNAMIX_DATA_FILE` environment variable if you keep
your operational history outside the repo.

## Check this installation

After the editable install, run `dynamix-health` for a text report or
`dynamix-health --json` for one machine-readable report. The command checks the
configured draw file, output directory and installed dependencies. A shallow
report can identify a missing prerequisite. It leaves forecast capability
unverified when model prerequisites are present.

Use `dynamix-health --deep --json` to try each model on synthetic history.
The three model families each share a 60-second budget across startup, forecasting
and cleanup. DynaMix uses locally cached model files.

For automation, capture stdout and check the command's exit code. Missing input,
missing core dependencies and an unusable output path produce a fatal report and
exit 2. A healthy installation exits 0.

A valid input with working core dependencies, writable output and zero runnable
models returns exit 0. The report says **degraded** and forecast capability
**unavailable**. An input rejected by the production loader returns exit 2 with
**fatal** health and **unavailable** forecast capability. This includes invalid
dates, missing series columns, out-of-range or fractional draw values, and
insufficient history for the default forecast.

Use synthetic input when attaching a health report to a support request. Reports include dataset dimensions.

## Usage

```bash
# 1. Forecast next step (per series or batch)
python run_cli.py --target TS_1 --horizon 5
python run_cli.py                  # all series, all models
python gui.py                      # Tkinter GUI

# 2. Backtest + export the candidate grid
python stat.py --statgrid-export incremental      # none|incremental|full
python stat.py --resume latest --statgrid-export full
python stat_report.py --checkpoint latest         # print a report from a checkpoint

# 3. Optimize / forecast over the StatGrid
python orchestrator.py --action optimize --run-id latest --optimizer all
python orchestrator.py --action forecast --run-id latest   # next-step tickets
```

Outputs are written under `Output/` (gitignored): StatGrid shards, optimizer state,
diagnostics, calibration reports, and `forecast.json`.

### GUI (click-driven, same workflow)

A Streamlit GUI wraps the CLIs so the whole loop (add draws → train → forecast) can be done with
buttons; it runs the same entrypoints as subprocesses and streams their logs, so results are
identical to the CLI. Install the extra and launch:

```bash
pip install -e .[gui]
dynamix-gui                 # opens the app in your browser
```

See the [User manual](docs/User_manual.md) §12 for the step-by-step. The legacy Tkinter GUI
(`python gui.py`) still works and coexists.

## Configuration

Central config is `src/dynamix/constants.py` (data columns, `INDEX_MODE`, model toggles,
training window, paths). Filesystem paths are anchored to the repo root and can be overridden
via environment variables: `DYNAMIX_DATA_FILE`, `DYNAMIX_OUTPUT_DIR`, `DYNAMIX_MODEL_CACHE_DIR`.
The optimizer has its own config dataclass `OptConfig` in `opt/opt_config.py`.

## Tests

Tests use a custom layered `unittest` runner (not pytest) that puts both the repo root and
`src/` on `sys.path`:

```bash
python run_tests.py                            # default layers (excludes optional)
python run_tests.py --include-optional         # add optional-dependency tests
python run_tests.py --layer core-unit          # run one layer
python run_tests.py --layer core-unit --pattern test_constants.py   # single file
```

Run via `run_tests.py` rather than `python -m unittest` directly — a bare unittest run from
the repo root will fail to import `dynamix.*` because `src/` won't be on the path.

A change to logic inside a function listed in the [U17 complexity inventory](pyproject.toml)
must extract the touched logic into a pure helper with focused tests in the same change.

## Project layout

```
DATA.csv               Input draw history
run_cli.py, gui.py     Stage 1 entrypoints (forecasting)
stat.py, stat_report.py  Stage 2 (backtest + StatGrid export / reporting)
orchestrator.py        Stage 3 entrypoint (optimize / forecast)
src/dynamix/           Forecasting library + central config (constants.py)
opt/                   Optimizer package (engine, strategies, state, diagnostics)
tests/                 Layered unittest suites
tools/                 Maintenance / QA / StatGrid utilities
docs/                  Architecture notes
```

## Notes

Entrypoints import the forecasting library via `from dynamix import ...` (run `pip install -e .`
so `dynamix`/`opt` resolve without `sys.path` hacks). The backtest module is `dynamix.stat`
(renamed out of the repo root so a plain `import stat` no longer collides with the standard
library).

**`DynaMix-python/` runtime source:** clone the external DynaMix source into this ignored
repository-root path to enable that family. It is not tracked in git.
`src/dynamix/dynamix_core.py` extends this project's
`dynamix` namespace to load the upstream subpackages without replacing the installed package.
The model files are loaded separately from Hugging Face. When the source or model is absent,
that family fails soft and the rest of the pipeline runs normally.
