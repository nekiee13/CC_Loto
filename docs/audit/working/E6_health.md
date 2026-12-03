# E6 static code health review — B-20261115-1345

Status: **Partial**. The AST helper `working/static_health.py` parsed 110 allowlisted Python files, exit 0; `working/build_health.py` combined the AST import graph with current Git history, exit 0. Neither imports or executes product code. The approved E7 runtime aggregate subsequently failed (191 tests, 2 failures, 1 error, 6 skipped); see `../evidence/E7_runtime_results.md`. Detailed static CSVs are in `evidence/static_functions.csv`, `exception_handlers.csv`, `security_pattern_hits.csv`, `module_sizes.csv`, `static_reachability.csv`, and `health_hotspots.csv`.

## Reachability and duplicate candidates

Import-only reachability classifies 38 modules as production-entry reachable, 65 as test-import reachable, and seven as no static import path. The seven are three package `__init__.py` markers and four standalone tools (`tools/darts/check_darts_params.py`, `tools/maintenance/fix_darts_install.py`, `tools/qa/verify_optconfig_casts.py`, `tools/statgrid/statgrid_merge.py`); all have a direct script or package role, so all seven file candidates are **rejected as dead-file findings**. `working/comment_blocks.py` screened all non-test allowlisted Python files and found **zero** consecutive comment-only blocks over ten lines (`evidence/long_comment_blocks.csv`). This does not detect separated or non-comment dead code. Dynamic imports/callbacks and file-level CLI use make the import graph insufficient to prove dead code. Individual symbol dead-code two-method review and full history cross-check remain open. Same-name private helpers (`_is_event_mode`, `_repo_root`, `_apply_training_window`) are duplication candidates, not proven equivalent; line-by-line comparison remains open.

A second dead-code screen through jCodeMunch `find_dead_code` returned zero candidates at confidence 0.8, but its own corpus adequacy reported `index_freshness_unknown` and capped proof confidence at 0.6. `get_dead_code_v2` likewise returned zero at 0.5 because two of three signals were nondiscriminating and maximum achievable confidence was 0.33. The 126 source hashes independently match the live worktree, but the index has no commit revision identity; these tool results are navigation/negative screens, **not proof that no dead symbol exists**. A future candidate still needs two current-file reference methods and entry/config/docs/public checks before confirmation.

[duplicate_helpers.md](duplicate_helpers.md) line-compares three repeated helper groups. Eight `_is_event_mode` functions are exact copies; three `_apply_training_window` variants are equivalent for common DataFrame inputs but edge equivalence is unverified; the webapp `_repo_root` differs intentionally in directory depth and fallback behavior, so it is rejected as an exact-copy candidate. Full near-copy and same-job-different-name analysis remains partial.

## Complexity and coupling

`branch_nodes` counts AST `if/if-expression/for/while/try/except/bool-op/match` nodes inside each function, including nested definitions, so it is a screening score, **not cyclomatic complexity**. Flag >10, high >20. The top 20 measured functions and ten module hot spots are in the tables below. Hotspot ranking is a heuristic of `2×incoming import sites + max branch nodes + 3×Git commits`; component assignment is available in `evidence/module_graph_nodes.csv`. A module can score highly from many import sites even if its own functions are short.

| Function | Branch nodes | Lines | Parameters |
|---|---:|---:|---:|
| `src/dynamix/stat.py:976 run_statistics` | 63 | 376 | 3 |
| `src/dynamix/entrypoints/gui.py:669 _run_forecast_worker` | 58 | 246 | 2 |
| `src/dynamix/pce_narx.py:225 predict_pce_narx` | 54 | 289 | 4 |
| `src/dynamix/stat.py:746 print_overlay_witness_report` | 28 | 92 | 4 |
| `tests/integration/test_integration.py:198 test_full_pipeline_simulation` | 24 | 74 | 1 |
| `tests/integration/test_integration.py:303 test_data_pipeline_integrity` | 23 | 61 | 1 |
| `src/dynamix/entrypoints/run_cli.py:250 run_batch_mode` | 21 | 93 | 3 |
| `src/dynamix/candidate_grid.py:171 _forecast_single_series` | 21 | 65 | 1 |
| `opt/opt_strategies.py:767 run_evolutionary` | 20 | 129 | 7 |
| `src/dynamix/dynamix_core.py:326 _prepare_context_tensor` | 20 | 88 | 1 |
| `src/dynamix/stat.py:547 update_stats_for_step` | 20 | 80 | 10 |
| `src/dynamix/darts_core.py:550 _selftest` | 20 | 73 | 5 |
| `src/dynamix/entrypoints/gui.py:543 on_run_forecast` | 19 | 70 | 1 |
| `opt/opt_data.py:219 resolve_slices` | 18 | 157 | 6 |
| `src/dynamix/darts_core.py:379 run_darts_forecast` | 18 | 101 | 4 |
| `src/dynamix/webapp/app.py:133 render_job_panel` | 18 | 71 | 6 |
| `src/dynamix/webapp/runner.py:39 _flags_for` | 18 | 55 | 2 |
| `opt/opt_data.py:76 load_statgrid_run` | 17 | 68 | 2 |
| `src/dynamix/stat.py:488 build_overlay_witness_for_step` | 16 | 54 | 2 |
| `tools/maintenance/fix_darts_install.py:53 main` | 15 | 519 | 0 |

| Module | Incoming sites | Max branch nodes | Git commits |
|---|---:|---:|---:|
| `dynamix.stat` | 4 | 63 | 5 |
| `dynamix.entrypoints.gui` | 2 | 58 | 2 |
| `dynamix.pce_narx` | 3 | 54 | 1 |
| `dynamix.webapp.app` | 1 | 18 | 12 |
| `dynamix.constants` | 23 | 0 | 3 |
| `opt.opt_strategies` | 12 | 20 | 3 |
| `opt.opt_data` | 14 | 18 | 2 |
| `opt.opt_engine` | 13 | 15 | 3 |
| `dynamix.candidate_grid` | 4 | 21 | 3 |
| `dynamix.webapp` | 17 | 0 | 1 |

## Tests and exceptions

`evidence/module_test_map.csv` is a static import/name map, not measured coverage. It maps 231 static `test_*` definitions in 66 test/helper Python files (E1); no direct mapping for `dynamix.entrypoints.stat_report` and `dynamix.webapp.app` was found. `working/test_quality_static.py` found one test with no direct assert node, `tests/core_unit/test_data_utils.py:158-168`; source review shows it checks that printing does not raise and invokes `self.fail` on an exception, so it is **not** an empty test, but it does not verify formatted content. Happy/edge-path quality remains open. AST found 233 broad exception catches and 69 handlers containing only `pass`/`continue` across all allowlisted files, including tests/tools. `data_utils.py:175-194` can drop malformed date rows silently; `run_cli.py:203-240` converts model errors to N/A. These are handling choices until contract and runtime evidence establish a defect.

Focused current-source search shows `tests/integration/test_stat_logic.py:279-281` explicitly expects `apply_round(NaN/±infinity)` to return zero; the F-009 concern is the **combination** with invalid truth becoming zero and `hit=1` in `candidate_grid.py:294-316`. No matching invalid-truth/hit assertion was found in `tests/contract/test_candidate_grid_golden.py`, `tests/contract/test_opt_data_contract.py`, or the rounding test. The data-loader tests in `tests/core_unit/test_data_utils.py:106-170` cover successful load, minimum history, missing file/column, table printing, and output directories, but do not directly assert dropped-row accounting for malformed dates or all-invalid TS rows. This is a static search limit, not measured coverage.

## Security and install hygiene

AST searched for `eval`, `exec`, `os.system`, pickle load, `torch.load`, `yaml.load`, subprocess, and file reads. It found zero direct `eval`/`exec`/`os.system`/`torch.load`/`yaml.load` calls, one `pickle.loads` (`opt/opt_state.py:65-67`), ten `subprocess.*` AST calls (some test `CompletedProcess` constructors), and 17 file-input calls. Separate source review found `_StatUnpickler` in `stat.py:651-662`: its `find_class` delegates to unrestricted base unpickling except one legacy alias. `dynamix-report --checkpoint` accepts an explicit path (`stat_report.py:276-305`) and loads it after opening the output report (`:310-320`). **Candidate F-008:** a checkpoint or optimizer state supplied by an untrusted party can invoke pickle deserialization behavior; trusted-local-artifact assumption should be explicit. `webapp.runner` passes an argv list to `Popen` without `shell=True` (`runner.py:96-129`); GUI's folder opener also passes a list (`entrypoints/gui.py:258-270`). This is offline pattern review, not a security audit or dependency vulnerability scan. Assignment-shaped secret scan had zero candidates (E0), not a proof of absence.

`pyproject.toml` supports Python >=3.11 and declares console scripts, while `requirements.lock` was resolved for >=3.12; fresh 3.11 lock-based install is not proven. README and user manual instruct editable install and optional GUI/MILP groups. `typing_extensions` is conditionally imported by an integration test (`tests/integration/test_stat_logic.py:31`) but not declared directly; `packaging` is lock-only and its test has an ImportError fallback (`tests/core_unit/test_packaging.py:44-49`). These are candidates until install/runtime validation. No fresh-install result is claimed.

## Maintainability and resource candidates

`working/maintainability_static.py` counted 184 public (non-leading-underscore) non-test/non-tool AST callable definitions; all have return annotations and 347/348 non-self parameters have annotations (99.7%). The single unannotated callback is `pce_narx.py:225`. No public function name failed a snake-case pattern. These AST counts include nested functions and do not distinguish class public API from module API. E1 recorded 157/569 public callable docstrings (27.6%) under its broader denominator. The same screen found 320 nontrivial numeric literal occurrences; examples are optimizer beam default `200` (`opt_config.py:109`), seed `123` (`:133`), and PCE fallback seed `42` (`pce_narx.py:413`). These values have nearby names/configuration, so the literal count alone is not a defect. Four `os.name` comparisons occur in web job control (`webapp/runner.py:120`, `:145`) and Tk folder opening (`entrypoints/gui.py:258`, `:262`); platform-specific behavior is intentional but merits cross-platform tests. Very large modules include `stat.py` (1379 lines), Tk GUI (992), `opt_strategies.py` (895), and orchestrator (715); detailed top-ten sizes are in `evidence/module_sizes.csv`. Style linter is unavailable; style examples beyond these screens remain open.

Performance **candidates, inferred only**: `opt_data.load_statgrid_run` reads and concatenates every grid part (`opt/opt_data.py:92-110`, W03/W04); `stat.run_statistics` has a 376-line control function and repeated model step work (`stat.py:976-1350`, W02); GUI forecast worker has a 246-line control path (`entrypoints/gui.py:669-914`, W07). No timing or memory measurement was made.
