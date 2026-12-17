# Installation Guide

How to install and verify the DynaMix Lottery Forecasting System. Reflects the packaged layout
(`pip install -e .`) introduced in E2 — see [PROGRESS.md](PROGRESS.md). For what the system
does, see [architecture.md](architecture.md); for the dependency surface, [SRS.md](SRS.md).

---

## 1. Prerequisites

- **Python 3.11 or 3.12** for the supported core profile; the owner-designated Windows 11 model
  runtime was verified on Python 3.13 on 2026-12-01. `requires-python` is `>=3.11`.
  Check binary-wheel availability before selecting another Python version.
- **pip** and **venv**. On some minimal Linux images these are separate OS packages
  (`python3-venv`, `python3-pip`); install them first (see Troubleshooting).
- A **C compiler** is only needed if you install `chaospy` on a Python/OS without a prebuilt
  `numpoly` wheel (`sudo apt install build-essential`).
- **git** to clone the repository.

---

## 2. Quick start (core)

```bash
git clone https://github.com/nekiee13/CC_Loto.git
cd CC_Loto

python -m venv .venv
. .venv/bin/activate                 # Windows: .venv\Scripts\activate

pip install -e .                     # editable install of the `dynamix` + `opt` packages
```

That installs the **core** dependencies (`pandas`, `numpy`, `scipy`, `scikit-learn`, `plotly`)
and makes the package importable with no `PYTHONPATH`/`sys.path` tweaking. Verify:

```bash
python -c "import dynamix.constants, dynamix.stat, opt.opt_config; print('install OK')"
```

> **Prefer conda?** For a path-based conda environment (easy to locate and delete) and a CUDA
> GPU build of PyTorch, see [§2b](#2b-alternative-install-conda-path-based-env-with-cuda-gpu).

---

## 2b. Alternative install: conda (path-based env, with CUDA GPU)

Use this if you prefer **conda** and want the environment in a **known folder** you can locate
and delete easily, and/or you want a **CUDA GPU** build of PyTorch. A *prefix* env
(`conda create -p <path>`) lives entirely under a directory you choose — unlike a *named* env
buried in conda's central store. This generic recipe uses Python **3.11**. The project owner's
Windows runtime uses Python 3.13; its verified package versions are listed below.

**1. Create the environment (Python 3.11) at a path you choose**

```bash
conda create -p ./.conda-env python=3.11 -y
conda activate ./.conda-env          # prefix envs are activated by path, not by name
```

The whole environment now lives under `./.conda-env` (use any path you like — inside or outside
the repo). To remove it later:

```bash
conda deactivate
conda env remove -p ./.conda-env     # or simply: rm -rf ./.conda-env
```

**2. Clone the repository**

```bash
git clone https://github.com/nekiee13/CC_Loto.git
cd CC_Loto
```

**3. Install core dependencies + the package**

```bash
pip install -r requirements.txt      # core runtime: pandas/numpy/scipy/scikit-learn/plotly + pulp
pip install -e . --no-deps           # make `dynamix` + `opt` importable and add the console scripts
```

`requirements.txt` lists **core** deps only; the model families (`chaospy`, `torch`, `darts`)
are commented out on purpose — install them in step 4. `--no-deps` skips re-resolving what
`requirements.txt` already provided. (Plain `pip install -e .` also works and is equivalent to
the venv quick-start in [§2](#2-quick-start-core).)

**4. Install PyTorch with CUDA, then the model families**

Install the CUDA build of PyTorch **first**, from the official index, so nothing installed later
pulls a CPU-only `torch`. Match the CUDA tag (`cu121`, `cu124`, …) to your driver — pick the
command from <https://pytorch.org/get-started/locally/>.

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu130   # example only; choose for your driver
pip install 'darts[torch]' chaospy                                      # Darts neural models + PCE-NARX
```

- **Darts** uses its `torch` extra for the six neural models. Installing it *after* the CUDA
  `torch` preserves the chosen GPU build. The bare `darts` package does not promise that backend.
- **DynaMix** additionally needs the external source under this repository's ignored
  `DynaMix-python/` directory and its model files from Hugging Face — see
  [§6](#6-optional-model-dependencies).

For the owner's Windows 11 / Python 3.13 Conda runtime, these exact versions were installed
and checked on 2026-12-01. Run from the repository root in PowerShell, replacing the prefix
with the chosen Conda environment path. Skip `conda create` if that prefix already exists:

```powershell
conda create -p '<conda-prefix>' python=3.13 -y
$lotoPython = '<conda-prefix>\python.exe'
& $lotoPython -m pip install -r requirements.lock
& $lotoPython -m pip install setuptools==78.1.0 wheel==0.48.0
& $lotoPython -m pip install torch==2.14.1 --index-url https://download.pytorch.org/whl/cu130
& $lotoPython -m pip install 'darts[torch]==0.48.1' 'chaospy==4.3.21' 'streamlit==1.68.0'
& $lotoPython -m pip install --no-build-isolation --no-deps -e .
git clone https://github.com/DurstewitzLab/DynaMix-python.git DynaMix-python
git -C DynaMix-python checkout 39cc55514a4c5a0c50534c092fd9c3d40abdabc8
& $lotoPython -m pip check
& $lotoPython -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

The upstream clone is source-only: do not install it as a second top-level `dynamix` package.
The first DynaMix forecast loads `config_3d-alrnn-v1.0.json` and
`dynamix-3d-alrnn-v1.0.safetensors` from `DurstewitzLab/dynamix` on Hugging Face into the
configured Hugging Face cache. An offline run requires both files already cached. This setup
produced one-step synthetic forecasts for DynaMix, PCE, GRU, LSTM, TCN, NBEATS, Transformer,
and TFT; it does not certify forecast quality or the complete production workflow.
Check [PyTorch's official wheel commands](https://pytorch.org/get-started/previous-versions/)
and [Darts package extras](https://pypi.org/project/darts/0.48.1/) before using these pins on
another machine. `requirements.lock` pins the core/MILP tier; the model dependency tree is not
fully locked, so capture an environment export when reproducing an exact run.

**5. Verify the installation (including GPU)**

```bash
python -c "import dynamix.constants, dynamix.stat, opt.opt_config; print('install OK')"
python -c "import torch; print('CUDA available:', torch.cuda.is_available())"   # expect True on a GPU box
python -c "from dynamix import device; print(device.describe_device())"          # expect: GPU (CUDA)
python run_tests.py --include-optional      # model-dependent tests now run instead of skipping
dynamix-cli --help
```

On a working GPU install: `torch.cuda.is_available()` prints `True`, the device label reads
`GPU (CUDA)` (also shown on the GUI Home page and sidebar), and the optional test layer runs
rather than skipping. Darts uses the GPU automatically when one is present (Lightning `auto`); to
*require* it, add `DARTS_FORCE_GPU = True` to `src/dynamix/constants.py` — this is guarded, so it
falls back to CPU (no crash) if no CUDA device is found.

---

## 3. Dependency tiers (extras)

Install only what you need. Each optional model family **fails soft** — if its dependency is
missing, that model is disabled with a warning and the pipeline still runs.

| Install command | Adds | Enables |
|-----------------|------|---------|
| `pip install -e .` | core | data layer, backtest, optimizer (greedy) |
| `pip install -e .[milp]` | `pulp` | MILP ticket selection (else greedy fallback) |
| `pip install -e '.[models]'` | `chaospy`, `torch`, Darts neural backend, DynaMix Python libraries | PCE-NARX, DynaMix, Darts model families; DynaMix also needs its external source and model files |
| `pip install -e .[dev]` | `coverage` | test-coverage tooling |
| combine: `pip install -e .[milp,dev]` | both | — |

The legacy Tkinter GUI needs **tkinter**, which is not a pip package — see
[§7](#7-gui-tkinter). The Streamlit GUI needs the `gui` extra.

---

## 4. Reproducible install (lockfile)

For an exact, pinned dependency set. The lock pins the latest releases (e.g. numpy 2.5, which
requires Python **>=3.12**), so it targets **Python 3.12+**. On 3.11, use the loose floors
(`pip install -e .`) instead — pip will resolve 3.11-compatible versions.

```bash
pip install -r requirements.lock      # pinned core + milp runtime (Python 3.12+)
pip install -e . --no-deps            # the package itself, against the locked deps
```

Regenerate the lock after changing `pyproject.toml` dependencies:

```bash
pip install -e .[milp]
pip freeze | grep -viE '^-e |dynamix-lottery|^coverage==|^pip==|^setuptools==|^wheel==' \
  | sort -f > requirements.lock   # (re-add the header comment lines)
```

---

## 5. Console scripts vs. shims

After `pip install -e .` five console scripts are available. Four map to repo-root
shims; `dynamix-gui` launches the Streamlit app:

| Console script | Shim | Purpose |
|----------------|------|---------|
| `dynamix-cli`    | `python run_cli.py`      | Stage 1 — forecasting CLI |
| `dynamix-stat`   | `python stat.py`         | Stage 2 — backtest + StatGrid export |
| `dynamix-opt`    | `python orchestrator.py` | Stage 3 — optimize / forecast |
| `dynamix-report` | `python stat_report.py`  | Print a report from a checkpoint |
| `dynamix-gui`    | — | Launch the Streamlit GUI (requires the `gui` extra) |

(`python -m dynamix.stat`, `python -m dynamix.entrypoints.run_cli`, … also work.) The repo-root
`*.py` files are thin shims that require the package to be importable (`pip install -e .` first).

---

## 6. Optional model dependencies

These are heavy and/or platform-sensitive; install only if you need that model family.

- **`chaospy`** (PCE-NARX) — pulls `numpoly`; use a binary wheel for your Python/OS or
  provide a compiler when a source build is needed.
- **`torch`** (DynaMix) — large; also requires the external DynaMix source
  (`dynamix.model.*`) under the repository root's ignored `DynaMix-python/` path and
  the model/config files from Hugging Face. The adapter extends the project's namespace
  package to load that source; do not install the upstream project over this package.
- **`darts[torch]`** (Darts deep models) — includes the neural backend and
  `pytorch-lightning`.

```bash
pip install -e '.[models]'  # model Python dependencies; then clone DynaMix source
# or pick one:
pip install -e . chaospy
```

---

## 7. GUI (tkinter)

`gui.py` / `dynamix.entrypoints.gui` uses Tkinter, which ships with CPython but is a **system
package** on Linux:

```bash
sudo apt install python3-tk       # Debian/Ubuntu
```

macOS/Windows python.org builds include it. A headless machine without a display cannot launch
the GUI (it will raise a Tcl/display error); use the CLI instead.

---

## 8. Verifying the install

```bash
# Run the layered test suite (model-dependent tests skip if their deps are absent)
python run_tests.py                       # default layers
python run_tests.py --include-optional    # also run optional-dependency tests

# Smoke-check the console scripts
dynamix-cli --help
dynamix-opt --help
```

A clean core install yields `OK (skipped=N)` — skips are model-dependent tests with no model
runtime installed, which is expected.

### Continuous compatibility checks

| Hosted environment | Dependencies and checks | Effect on CI |
|---|---|---|
| Ubuntu, Python 3.11 and 3.12 | Editable core, MILP and coverage. Default tests, native POSIX Stop, installed Health and committed input. | Blocking |
| Windows, Python 3.12 | Editable core, MILP and Streamlit. All six default layers, including required native Stop, GUI, and browser tests. | Advisory during initial rollout |
| Ubuntu, Python 3.13 and 3.14 | Separate editable core, MILP and dev environments. Each installs and runs the default tests independently. | Advisory canaries |
| Ubuntu, Python 3.12 | Separate GUI/Health, optional-dependency and pinned lockfile checks. | GUI/Health and lockfile blocking. Optional dependencies advisory. |

A blocking check changes the workflow result when it fails. GitHub branch
protection and required checks are configured separately.

Inspect the compatibility job's summary and individual step outcomes for the
exact commit and attempt. Select the artifact for that profile, Python version
and attempt number. The test results artifact lists counts, skips and
durations by layer when the test runner reaches discovery. The summary records
setup, dependency, installed import, test and evidence failures separately.
Use the failure traceback to distinguish an interpreter or package runtime
problem from a test assertion. Missing optional model runtimes appear as named
skips when the test supports their absence. If the summary is missing, inspect
the job log and runner status for provisioning, cancellation or reporting
failures. A green workflow can contain an advisory failure.

A failed canary gives an early compatibility warning. A passing canary
establishes the tested core profile on that runner. The production environment
described in this guide is verified separately.

Catalogue real compatibility failures with owner approval under the
`ci-compatibility` label. Check open issues for the same platform, Python
version, failing phase and underlying error before creating one. Record the
exact commit and run attempt, raw step result and relevant log excerpt. Update
an existing match only when the attempt isn't already recorded. The workflow
keeps read-only permissions. Windows rollout starts advisory. Promote it in a
separate reviewed change after the first actual hosted pass and verify that
the promoted Windows job passes with failure propagation enabled.

---

## 9. Configuration

- **Input data:** `DATA.csv` at the repo root (`Date, TS_1..TS_7`, one row per draw). Override
  its location with `DYNAMIX_DATA_FILE`.
- **Output location:** defaults to `Output/` (gitignored). Override with `DYNAMIX_OUTPUT_DIR`.
- **Model cache:** override with `DYNAMIX_MODEL_CACHE_DIR`.

```bash
export DYNAMIX_DATA_FILE=/path/to/DATA.csv
export DYNAMIX_OUTPUT_DIR=/path/to/Output
```

Other tunables live in `src/dynamix/constants.py` (forecasting/stats) and `opt/opt_config.py`
(optimizer).

---

## 10. Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `No module named 'pip'` / `ensurepip` in a new venv | OS image lacks `python3-venv`/`python3-pip` | `sudo apt install python3-venv python3-pip`, recreate the venv; or bootstrap pip: `curl -sS https://bootstrap.pypa.io/get-pip.py \| .venv/bin/python` |
| `Failed building wheel for numpoly` … `gcc: not found` | `chaospy` building from source without a compiler | `sudo apt install build-essential` (Linux), or use Python 3.11/3.12 where wheels exist |
| `ModuleNotFoundError: No module named 'dynamix'` | package not installed | `pip install -e .` (the root `*.py` shims require it) |
| `pip install` picks no wheel for a chosen Python version | one or more model dependencies lack a compatible binary | use a verified Python/version combination such as the Windows 3.13 setup above, or check each dependency's wheel list |
| `ModuleNotFoundError: No module named 'tkinter'` | Tkinter not installed | `sudo apt install python3-tk` (GUI only) |
| `PyTorch is not installed. DynaMix forecasting is disabled.` | informational | install `.[models]` only if you want DynaMix |
| `torch.cuda.is_available()` is `False` on a GPU machine | driver or selected Torch wheel does not provide a usable CUDA runtime | choose the CUDA wheel for the driver from the [official PyTorch selector](https://pytorch.org/get-started/locally/), then verify the device before installing `darts[torch]` |

---

## 11. Uninstall / clean

```bash
pip uninstall dynamix-lottery
deactivate && rm -rf .venv           # remove the environment
rm -rf dynamix_lottery.egg-info Output/   # build/output artifacts (gitignored)
```
