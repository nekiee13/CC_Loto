# Open questions

| ID | Raised by | Question | Status |
| --- | --- | --- | --- |
| Q-01 | T0.3 | Will the owner approve an isolated virtual environment and any missing analysis tools after the G1 tool review? | Resolved for the exact G3 v2 isolated runtime; no broader installation approval inferred. |
| Q-02 | T0.1 | Should product maintenance scripts under `tools/` be included in the architecture/behavior diagrams or documented only as auxiliary entry points? | **Owner decision:** document as auxiliary entry points. Show one in a workflow diagram only where the workflow actually calls it. |
| Q-03 | E5/G3 | Should malformed dates and all-invalid TS rows fail, be counted and skipped, or be silently omitted? | **Resolved:** the owner chose stop and report; F-005/F-006 implemented it in published `8e3db84`, with Claude's publication and CI confirmation in `CC_20261201T010243Z_f005-f006-publication-confirmed` and `CC_20261201T010244Z_f005-f006-ci-confirmed`. |
| Q-04 | E5/G3 | Should malformed integer StatGrid fields fail or become zero? | **Resolved:** the owner chose stop and report file, row, column and value; F-007 implemented it in published `a5d8a74`, with Claude's publication and CI confirmation in `CC_20261201T004533Z_f007-publication-confirmed`. |
| Q-05 | E6 | Are checkpoint and optimizer-state files guaranteed to be trusted local artifacts? | **Resolved:** the owner accepted location-only restriction and the residual risk of bytes planted within allowed local folders in `CC_20261130T235911Z_owner-f008-q06-decisions`. F-008 was published as `88be2ee`; Claude confirmed the published blobs and CI in `CC_20261201T141751Z_f008-publication-confirmed`. |
| Q-06 | E5/E6 | Can zero be a valid truth value in a candidate grid, and how should non-finite predictions be scored? | **Resolved for historical truth and non-finite predictions:** the owner chose T1+ positional integer bounds (TS_1..TS_7: 1..46, 2..47, 3..48, 4..49, 5..50, 1..11, 2..12) and P2 skip/count/report for non-finite model outputs in `CC_20261130T235911Z_owner-f008-q06-decisions`. F-009 implemented both in published `4c1255c`, with Claude's publication and CI confirmation in `CC_20261201T184600Z_f009-publication-confirmed`. An optional capped-error scoring rule for finite predictions remains a separate undecided product choice. |
| Q-07 | E7 | Which Python/platform and model families must have full workflow certification? | **Owner-decided; execution evidence independently fact-checked.** The Windows 11 Pro/Python 3.13/RTX 4090 runtime exercised all eight required models and the CLI, backtest/StatGrid, optimizer/ticket forecast, report, Streamlit and Tkinter paths on synthetic inputs. A subsequent owner `DATA.csv` batch run passed a corrected pass/fail gate; the input was unchanged and no contents or forecasts enter this record. The first gate result was invalid because its checker expected the single-target heading from a batch CLI run; it is retained as a failed check, not relabeled passed. Claude found no unsupported statement or missing blocking evidence in `CC_20261203T041805Z_q07-terminal-factcheck` and classified the explicit second run as non-blocking owner-awareness note N-Q7-1. See the evidence and limitations below. Audit-material publication and M4 remain separate owner gates. |

## Q-07 independently fact-checked execution evidence

The owner's scope is recorded in `CC_20261201T234912Z_owner-fh-q07-m4-decisions`:
Windows 11 Pro, Python 3.13 Conda `Loto` environment, NVIDIA RTX 4090;
DynaMix, PCE, GRU, LSTM, TCN, NBEATS, Transformer and TFT. The verified
runtime has CUDA Torch 2.14.1+cu130, Darts 0.48.1, Chaospy 4.3.21 and
Streamlit 1.68.0. The private scratch `pip_freeze.txt` has 96 lines and
SHA-256 `A9706B53B85F326FB233F1ED0FA72C201DC609B095C91742E0334AA3CFC1120A`.
The runtime prerequisites are published through `2695ca5`; all four jobs in
hosted CI run `46779259354` succeeded. Hosted CI does not exercise this
Windows GPU workflow.

The synthetic single-target `run_cli.py --target TS_1 --horizon 1 --window 200`
exited 0 with eight model rows and no `N/A`. The legacy Tkinter forecast button
completed a PCE forecast in a withdrawn test window (exit 0). Streamlit's
`AppTest` clicked a single-series forecast, completed its CLI subprocess
(exit 0), and displayed eight model rows without `N/A`; the actual Streamlit
server separately returned HTTP 200 on its health endpoint. These are GUI
smoke checks, not manual visual review.

The synthetic `stat.py` backtest completed step 151/151 at input index 200
after a program-checkpoint resume. The first process ended during an earlier
tool/session interruption without a captured exit, so it is **unknown**; the
resumed `stat.py --resume latest --statgrid-export full --statgrid-dedupe`
process exited 0 and saved the final step-200 checkpoint. Its full StatGrid
has 16 shards, 16,842 rows and 8,421 expected distinct index/series/model
cells, with matching manifest/CSV counts, no duplicate deduplication keys and
no missing eligible cells. PCE is ineligible for the first five backtest
indices and present thereafter. `stat_report.py --checkpoint latest` exited 0
against the final checkpoint. `orchestrator.py` optimization and ticket
forecast both exited 0 on that complete grid; the summary contains greedy,
MILP and bandit results, and the forecast contains five structurally valid
seven-entry tickets. Full logs and machine-readable gate statuses are retained
outside the repository in the Q-07 scratch directory.

Only after those synthetic gates completed, a batch `run_cli.py --horizon 1
--window 200` gate ran against the owner's `DATA.csv`. Its first checker
returned failure because it required `[Final Forecast Result]`, the heading
for single-target mode, while batch mode prints `[Batch Forecast Matrix]`.
The checker discarded the first run's captured stdout, so that attempt does
not establish a forecast result. A corrected checker repeated the batch run;
its direct process exited 0, all eight model rows were present with valid
bounded integer cells and no `N/A`, and its private status recorded `pass=true`
and `data_unchanged=true`. No owner-data values or forecasts were persisted in
the checker status or this record. The original failed status remains retained.

At published `2695ca5`, native default validation exited 0 (218 tests,
0 skips), native optional validation exited 0 (254 tests, 4 skips), and the
support aggregate exited 0 with coordination 0 errors/0 warnings, handoff
0 errors, four schemas parsed and focused support contract passed. Claude
independently checked the two working records, synthetic logs and statuses,
owner-data pass/fail statuses and checker logic in
`CC_20261203T041805Z_q07-terminal-factcheck`; its verdict found no blocking
evidence gap. N-Q7-1 records that the successful owner-data gate was a fresh
second run after correction of the first checker's false failure. This is
execution evidence only: it does not establish forecast quality, M4
acceptance or a published audit record. The owner's separate audit-material
publication decision remains open.
