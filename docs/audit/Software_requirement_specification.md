# Reconstructed software requirements — E9 review version

How to read this: this is a **descriptive reconstruction**, not a new product authority. Baseline **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`. The historical `docs/SRS.md` describes itself as reverse engineered as of 2026-06-29 (`docs/SRS.md:1-9 @ B-20261115-1345`). Its old “shall” statements are recorded as documented intent, not renewed as current obligations. The owner-designated enhanced plan remains Proposed. Terms use the shared [glossary](glossary.md#shared-glossary). The E2 claim sample limits this reconstruction; wider claim coverage remains open. E10 completed the reverse module trace. E8 diagrams are rendered. The owner [accepted this bounded audit document](working/G4_owner_decision.md) at G4.

**State key:** Met = current code plus applicable test observation. Partly met = implementation exists but a relevant failure or unsupported branch remains. Not met = direct contradictory evidence. Not verified = static implementation seen but workflow outcome not established. These states do not certify forecasting value.

## Functional reconstruction

| ID | Descriptive behavior and origin | Feature / workflow | Current implementation and tests | State |
|---|---|---|---|---|
| AR-F01 | Read a CSV with Date and seven positional series; Documented in `docs/SRS.md:23-29,93-110 @ B-20261115-1345`. | Data intake, W01/W02 | `src/dynamix/data_utils.py:300-333 @ B-20261115-1345`; `tests/core_unit/test_data_utils.py:106-170` and G3 synthetic S01-S05 | Partly met: valid synthetic input loads; invalid-row semantics open (F-005/F-006). |
| AR-F02 | Forecast selected or all series with available model families; Documented in `docs/SRS.md:127-139 @ B-20261115-1345`. | Forecast, W01 | `src/dynamix/entrypoints/run_cli.py:191-342 @ B-20261115-1345`; static test mapping `tests/core_unit/test_forecast_display.py`; help verified, full models not run | Not verified |
| AR-F03 | Rolling-origin backtest and candidate-grid export; Documented in `docs/SRS.md:141-153 @ B-20261115-1345`. | Backtest/StatGrid, W02 | `src/dynamix/stat.py:976-1350 @ B-20261115-1345`; `tests/contract/test_candidate_grid_golden.py`, `tests/integration/test_stat_logic.py`; aggregate failed for other causes | Not verified end to end |
| AR-F04 | Load a StatGrid and optimize a ticket portfolio; Documented in `docs/SRS.md:23-29,155-190 @ B-20261115-1345`. | Optimize, W03 | `src/dynamix/entrypoints/orchestrator.py:398-569`, `opt/opt_data.py:76-143 @ B-20261115-1345`; `tests/core_unit/test_opt_engine_math.py`, `tests/contract/test_optimizer_choices.py`; full run not executed | Partly met: grid input coercion F-007, domain impact open. |
| AR-F05 | Produce next-step tickets and forecast JSON; Documented in `docs/SRS.md:23-29 @ B-20261115-1345`. | Ticket forecast, W04 | `src/dynamix/entrypoints/orchestrator.py:570-691,382-395 @ B-20261115-1345`; `tests/integration/test_orchestrator_uses_module.py`; full run not executed | Not verified |
| AR-F06 | Resume or report from a checkpoint; Documented in `docs/SRS.md:141-153 @ B-20261115-1345`. | Checkpoint/report, W02/W05 | `src/dynamix/stat.py:636-662`, `src/dynamix/entrypoints/stat_report.py:276-351 @ B-20261115-1345`; no direct static test mapping for report entry point | Not verified |
| AR-F07 | Offer Tk and web user controls; Observed in package manifest `pyproject.toml:27-39 @ B-20261115-1345`. | GUI, W06/W07 | `src/dynamix/webapp/launch.py:20-37`, `src/dynamix/entrypoints/gui.py:669-914 @ B-20261115-1345`; `tests/webapp/test_runner.py`; interactive workflows not run, normal-completion cleanup error F-012 | Partly met |
| AR-F08 | Expose CLI, backtest, optimizer, report, and web commands; Observed in manifest `pyproject.toml:32-39 @ B-20261115-1345`. | Entry points, W01-W06 | Target modules exist; four module help commands verified in G3 v2 (`evidence/E7_runtime_results.md`); web GUI launch not run | Partly met |

## Quality and environment reconstruction

| ID | Descriptive source / behavior | Current evidence | State |
|---|---|---|---|
| AR-Q01 | Python `>=3.11`, documented by `pyproject.toml:5-10 @ B-20261115-1345`. | G3 v2 installed on Python 3.13.13 only; fresh 3.11 lock install not run. | Not verified across declared range |
| AR-Q02 | Optional dependencies can be omitted, inferred from `pyproject.toml:21-29` and import guards in `src/dynamix/dynamix_core.py:37-75 @ B-20261115-1345`. | G3 v2 logged missing optional PyTorch, chaospy, Darts and skipped associated paths; full fallback correctness not run. | Partly met |
| AR-Q03 | Reusable test runner with core, contract, integration, state, webapp, optional layers, observed in `run_tests.py:29-53,118-147 @ B-20261115-1345`. | G3 v2 default aggregate ran 191 tests, failed 2 plus 1 error, skipped 6. | Partly met |
| AR-Q04 | Output, data, and model-cache paths may be overridden by environment; observed in `src/dynamix/constants.py:73-87 @ B-20261115-1345`. | G3 v2 isolated those paths outside repo; complete workflow write coverage not proven. | Partly met |

## Trace and orphan work

The functional table is the requirement → feature → workflow → module → test trace. Missing direct test links are stated in AR-F06; a static import/name map is `evidence/module_test_map.csv`, not measured coverage. No behavioral row above contains a new “shall” sentence because no current controlled source was established as authority to issue one.

| Quality ID | Feature / workflow | Main module or authority | Test or validation link |
|---|---|---|---|
| AR-Q01 | Package installation / setup | `pyproject.toml`; no product module alone proves the Python range | T7 isolated Python 3.13 install only; 3.11 remains unverified |
| AR-Q02 | Optional forecast models / W01–W02 | `dynamix.dynamix_core`, `dynamix.pce_narx`, `dynamix.darts_core` | T7 optional-model warnings; full fallback behavior unverified |
| AR-Q03 | Native verification / W08 | `run_tests.py`, `tests/` | T7 aggregate failed; command-scoped contract recheck passed |
| AR-Q04 | Runtime path configuration / W01–W07 | `dynamix.constants`, `opt.opt_config` | T7 external input/output/cache overrides; full path coverage unverified |

The [reverse module trace](evidence/module_feature_trace.csv) classifies all **110/110** baseline Python modules by feature and component. These are **inferred path/component mappings**, not measured runtime coverage. Sixty-six test/helper modules map to verification; four auxiliary tools have a stated QA/maintenance purpose but **no product requirement**. No module is left without an audit purpose. Sixteen modules have no direct static test mapping. Fourteen are shims, package markers, the runner, or auxiliary tools. The two product entry/UI modules are `dynamix.entrypoints.stat_report` and `dynamix.webapp.app`. A missing direct static map does not prove absence of dynamic or indirect tests. No implementation location was invented for an unverified requirement.
