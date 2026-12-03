# E7 approved v2 runtime results — 2026-11-15

**Later addendum:** the owner approved an isolated, command-scoped Git safe-directory contract recheck. It passed 31 tests with native exit `0`; see [G3 contract recheck result](G3_contract_recheck_result.md). The original G3 v2 contract and aggregate failures below remain their literal historical results. The aggregate was not rerun.

Owner approved the exact `docs/audit/working/run_g3_v2.ps1` script, SHA-256 `81211fd274339dab2a50a881bd51a06268c39d1e163fccce15203ca15c71dccb`, by replying “proceed” to the explicit v2 request. Working directory: `<repo-root>`. Commands and external output locations are specified in `working/run_plan_v2.md`. The script ran first with `sandbox_permissions=require_escalated` for package-index access and then unchanged in the default sandbox to test whether the Git ownership failure depended on escalation. **Both script invocations exited 0 because the wrapper logs failing test exits but does not propagate them. The aggregate itself failed.** The second invocation overwrote same-named external logs; the first invocation's salient outcomes were captured in the agent record and are restated below. Full current logs and `command_exits.csv` are under `<external-temp>\CC_Loto_Audit_20261115\runtime\`.

| Command label and exact argv (prefix `<venv>\Scripts\python.exe`) | First exit | Second exit | Final observed result |
|---|---:|---:|---|
| `venv_create`: Python 3.13.13 `-m venv <venv>` | 0 | 0 | passed |
| `requirements_install`: `-m pip install -r requirements.lock` | 0 | 0 | passed with first-run yanked-pandas warning |
| `support_deps_install`: `-m pip install PyYAML jsonschema` | 0 | 0 | passed |
| `synthetic_input`: `docs\audit\working\make_synthetic_input.py` | 0 | 0 | passed; invented 240-row CSV outside repo |
| `cli_help`: `-m dynamix.entrypoints.run_cli --help` | 0 | 0 | passed |
| `stat_help`: `-m dynamix.stat --help` | 0 | 0 | passed |
| `opt_help`: `-m dynamix.entrypoints.orchestrator --help` | 0 | 0 | passed |
| `report_help`: `-m dynamix.entrypoints.stat_report --help` | 0 | 0 | passed |
| `core_unit`: `run_tests.py --layer core-unit --pattern test*.py --verbosity 1` | 0 | 0 | passed: 42 tests |
| `contract`: `run_tests.py --layer contract --pattern test*.py --verbosity 1` | 1 | 1 | failed: 31 tests, 1 failure, 1 skipped |
| `state_integrity`: `run_tests.py --layer state-integrity --pattern test*.py --verbosity 1` | 0 | 0 | passed: 3 tests |
| `aggregate`: `run_tests.py --pattern test*.py --verbosity 1` | 1 | 1 | failed: 191 tests, 2 failures, 1 error, 6 skipped |
| `synthetic_cases`: `docs\audit\working\synthetic_runtime.py` | 0 | 0 | passed: 9/9 behavior predictions matched; this does **not** certify domain correctness |

`<venv>` = `<external-temp>\CC_Loto_Audit_20261115\venv`. The script set `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH` to root and `src`, `DYNAMIX_DATA_FILE` to the invented CSV, and output, model cache, temp, plot cache, and logs to the external runtime root. Optional heavy models and GUI startup were not run. The aggregate's six default layers ran; its six skipped tests remain skipped. Separate optional layer is **not-run**.

## Failures and warnings

1. **Contract Git ownership failure, environmental:** `tests.contract.test_repo_artifacts.TestRepoArtifacts.test_no_committed_gitlinks` calls `git ls-files`; Git returned 128 with “detected dubious ownership” for `<repo-root>` (`tests/contract/test_repo_artifacts.py:40`). The same failure occurred in both escalated and default runs, so escalation alone does not explain it. No global Git trust setting was changed. A later approved command-scoped safe-directory rerun passed; see the addendum above.
2. **Integration contract failure, product-source evidence:** `tests.integration.test_entrypoints_import.TestNoSysPathManipulation.test_no_sys_path_insert_in_sources` found `sys.path.insert` in `src/dynamix/dynamix_core.py:214,218`. Current source confirms both statements. This is F-011, confirmed against current source and failed test; no product fix is authorized by this audit.
3. **Webapp process-log cleanup error, Windows:** `tests.webapp.test_runner.TestProcessLifecycle.test_start_streams_to_log_and_completes` raised `PermissionError [WinError 32]` removing a temporary `job.log` after child completion. `webapp/runner.py:113-130` opens a log handle; `is_running` and `returncode` (`:133-138`) do not close it; `stop_job` (`:141-158`) closes it only on explicit stop. Test source `tests/webapp/test_runner.py:132-140` waits for completion but does not call `stop_job`. This is F-012, confirmed in two runs and source review.
4. **Locked pandas warning:** First install selected pandas `3.0.4` from `requirements.lock`; pip warned it is yanked, stating “Reported segfaults with datetime-related functionality.” Install exit was 0. This is F-010, a dependency-health concern, not an observed crash. Current second-run install log may omit the warning because the package was already installed; the first warning was inspected before the rerun.
5. Optional-model warnings: PyTorch not installed, DynaMix forecasting disabled; `chaospy` not installed and PCE skipped; `darts` unavailable. These match fail-soft optional behavior and are not reclassified as passed model checks.

## Synthetic transformation results

The nine cases in external `synthetic_results.json` all matched hand-derived **code behavior**: normal loader 3 rows; malformed date retains 2/3; missing TS column raises; duplicate event date retains 3/3; all-invalid TS row retains 2/3; normal grid 2 rows; invalid grid index becomes zero; empty grid raises; missing required grid column raises. S02, S05, and S07 therefore verify the predicted loss/coercion behavior. Whether that behavior violates the domain contract remains an open owner/product-source question. S11 (invalid truth plus NaN prediction can credit a hit) was not in the approved nine-case script and remains static only.

## Post-run integrity and limits

Read-only comparison after the first run found 45 preserved pre-audit status paths with 0 hash mismatches; outside-audit status count 45; HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`; cached `origin/main` divergence `0 0`. A final post-second-run check is recorded in `working/progress_log.md`. No audit-caused repository write outside `docs/audit/` was observed. The runtime logs are disposable external artifacts and were overwritten by the second identical script invocation; evidence here retains exact outcome counts, warnings, and paths. No test failure was repaired or suppressed.
