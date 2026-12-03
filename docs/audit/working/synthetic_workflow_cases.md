# E5 synthetic workflow case catalogue — B-20261115-1345

All inputs are invented. This is a **design**, not a claim that every workflow was executed. Expected results below are hand-derived from the named code checks; where product intent is undefined, the expectation is explicitly open. The approved E7 script executed only the nine loader/StatGrid transformation cases in `synthetic_runtime.py`, not complete forecasting, optimization, report, or GUI workflows. Full workflow runs need a new exact G3 command approval. No `DATA.csv` or golden fixture content is used.

| Workflow | Case | Invented input | Hand-derived expected observation and basis | Static prediction / runtime state |
|---|---|---|---|---|
| W01 CLI forecast | Normal | 240 dated rows with seven integer TS fields, target `TS_1`, horizon 1 | Loader should retain 240 rows; CLI should print one result row per enabled model (`run_cli.py:348-374`, `:191-244`). Numeric predictions have no hand-computable oracle without models. | Full CLI not-run; optional models may show N/A/skipped. |
| W01 | Edge A | Horizon 0 | Error log; no model call (`run_cli.py:358-360`). | Not-run; script-level exit may be 0 because `main` returns. |
| W01 | Edge B | Target `TS_99` | Error log; no forecast (`run_cli.py:368-371`). | Not-run. |
| W01 | Edge C | Missing explicit CSV / missing configured path | Loader error logged and returned (`data_utils.py:114-152`; `run_cli.py:362-366`). | Not-run; path fallback complicates exact setup. |
| W02 stat backtest | Normal | 240 invented rows, export `none`, optional models absent | Directories and checkpoint/report path may be created (`stat.py:976-1010`); exact numeric stats require model oracle. | Full workflow not-run. |
| W02 | Edge A | `--statgrid-export invalid` | argparse rejects option before `run_statistics` (`stat.py:1362-1375`). | Not-run. |
| W02 | Edge B | 1 invented valid row | Loader/history minimum should fail or no evaluation steps; exact behavior requires runtime (`data_utils.py:280-288`; `stat.py:1025-1350`). | Expected product behavior open; not-run. |
| W02 | Edge C | `--resume` points to missing checkpoint | Resume lookup should fail before normal continuation (`stat.py:660-685`, `:976-1350`). | Exact user-visible error open; not-run. |
| W03 optimizer | Normal | Valid two-step synthetic StatGrid with all required columns, optimizer `greedy` | Grid loads two rows; later slice/strategy output requires more than two steps and has no hand-computable oracle (`opt_data.py:76-143`, `:219-375`). | Loader case executed; whole optimizer not-run. |
| W03 | Edge A | No StatGrid directory | `FileNotFoundError` (`opt_data.py:88-90`). | Not-run. |
| W03 | Edge B | Empty grid part | `ValueError` (`opt_data.py:109-112`). | Transformation case S08 matched; workflow not-run. |
| W03 | Edge C | Missing `dataset_index` column | `ValueError` (`opt_data.py:114-116`). | Transformation case S09 matched; workflow not-run. |
| W04 ticket forecast | Normal | Prior valid StatGrid and 240 invented TS rows | Forecaster should fit training slice, build candidates, write forecast JSON (`orchestrator.py:570-691`, `:382-395`); tickets cannot be hand-derived from this small case. | Not-run. |
| W04 | Edge A | Missing StatGrid directory | `FileNotFoundError` on grid load (`opt_data.py:88-90`). | Not-run. |
| W04 | Edge B | Empty grid | `ValueError` from loader or empty step check (`opt_data.py:109-112`; `orchestrator.py:597-600`). | Not-run as workflow. |
| W04 | Edge C | Bad `dataset_index='bad'` among valid rows | Loader coerces to zero; possible slice distortion (`opt_data.py:118-143`). | S07 confirmed coercion, forecast effect unknown. |
| W05 checkpoint report | Normal | Made-up trusted dict checkpoint with required `stats`/distribution keys | Text report file and console output (`stat_report.py:310-350`); exact formatting requires constructing valid state types. | Not-run. |
| W05 | Edge A | Missing checkpoint path | Prints error and returns (`stat_report.py:303-308`). | Not-run; likely exit 0, unverified. |
| W05 | Edge B | Malformed pickle bytes in a temp file | Raises during `_StatUnpickler.load`, restores stdout and closes report (`stat.py:660-662`; `stat_report.py:319-350`). | Not-run; use only self-created bytes. |
| W05 | Edge C | Valid pickle that is not a dict | `TypeError` (`stat_report.py:223-233`). | Not-run. |
| W06 Streamlit runner | Normal | UI chooses a supported action with invented options | `build_command` returns Python argv list and `start_job` writes a job log (`webapp/runner.py:96-130`). | Tests covered runner helpers; GUI startup not-run. |
| W06 | Edge A | Unknown action string | `ValueError` (`webapp/runner.py:96-100`). | Not-run as UI workflow. |
| W06 | Edge B | Child exits nonzero | `job_view` should report return state; exact UI message requires callback run (`webapp/runner.py:133-224`). | Not-run as UI workflow. |
| W06 | Edge C | Child finishes on Windows | Log file must be releasable before temp cleanup; E7 observed `WinError 32` in test. | Verified failing test F-012, full UI not-run. |
| W07 Tk GUI | Normal | User selects `TS_1` and runs forecast on invented CSV | Worker calls enabled models and updates UI (`entrypoints/gui.py:669-914`). | GUI not-run; display/model oracle unavailable. |
| W07 | Edge A | User cancels cache clear | No deletion (`entrypoints/gui.py:627-634`). | Not-run. |
| W07 | Edge B | Cache path absent | Info dialog, no deletion (`entrypoints/gui.py:620-625`). | Not-run. |
| W07 | Edge C | Cache removal fails | Error dialog and logged exception (`entrypoints/gui.py:635-643`). | Not-run. |

The normal cases establish input shape and output category only. For model-dependent workflows, expected numeric forecasts and optimizer scores remain **Unknown** until a controlled oracle exists. The cases should not be called “passed” because the code accepts an input or a test reaches a helper. Runtime check selection requires exact G3 approval and the audit's output isolation review.
