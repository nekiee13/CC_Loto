# CC_Loto as-is state

This is the maintained current-state record for the repository. It describes observed facts, inferences, and unknowns; product requirements remain in the [enhanced upgrade plan](plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md), whose header is still `Proposed`. Reconcile this page with live Git and validation whenever an operational handoff is published. The [support status path](../support/current-status.md) is a pointer to this page, not a second status record.

**Observed baseline:** Local and published `main` matched at `1ba897a7bfd8897f1eea6d1b51c3108ada536b63` on 2026-12-04. At reconciliation start nothing was staged. The owner’s local `DATA.csv` edit, generated coordination board and untracked working material remain separate.

The former 2026-06-29 AS-IS snapshot is preserved in Git at `9f17a34:docs/AS-IS.md`. References to its Python 3.14 environment and 51-of-52 test count in older plans describe that dated snapshot, not today's repository.

## Repository and product

**Observed:** The published tree contains 293 tracked files, including 139 Python files (the counts include published audit material). [`pyproject.toml`](../pyproject.toml) defines the installable `dynamix-lottery` package, version `0.1.0`, Python `>=3.11`, five console entry points, `dynamix` under `src/`, and `opt` at the repository root. Root entry-point files are thin shims. [`run_tests.py`](../run_tests.py) has core-unit, contract, optimization-core, state-integrity, integration, webapp, and optional layers; the optional layer is excluded from its default aggregate.

**Observed in source:** The package has CSV intake, forecasting, backtest/StatGrid export, optimization, checkpoint reporting, and Tk/Streamlit entry points. The [root README](../README.md) and [architecture](architecture.md) provide scope-specific detail. The [audit resolution register](audit/working/current_resolution.md) records F-001–F-012 as fixed or dispositioned, plus NF-1/NF-2; the bounded audit packet was published at `9bffc8f`. Q-07 has separately reviewed execution evidence for the required model families, including a corrected owner-input batch gate. **Unknown:** real-input forecast quality and end-to-end production readiness; the execution gates do not establish either. `DATA.csv` contents remain outside support records and indexes.

## Validation and hosted CI

**Observed locally at the support M4 baseline `9bffc8f`:** A clean clone's native default aggregate exited `0` with 218 tests, one skipped, and no failures or errors. The aggregate including optional tests exited `0` with 254 tests, 19 skipped, and no failures or errors. The fast support aggregate exited `0`: coordination 0 errors/0 warnings, handoff 0 validation errors, four schemas parsed, and focused support contract passed; optional and hosted checks were `not-run` by that local support command. The full commands, logs, skip reasons, and rollback limit are in the [M4 evidence package](../support/milestones/M4_evidence_2026-12-04.md). These are results at `9bffc8f`, not a fresh native run at the current tip.

**Hosted CI at the baseline:** [Run 47385182395](https://github.com/nekiee13/CC_Loto/actions/runs/47385182395) passed all four Ubuntu jobs for `1ba897a`: core on Python 3.11 and 3.12, lockfile installation on 3.12, and optional-dependency tests. Windows execution evidence is recorded separately in the audit and M4 package.

**Observed:** The owner explicitly signed off **support-workflow M4** in the [separate decision record](../support/milestones/M4_decision_2026-12-04.md), published at `704cf4b` with its frozen evidence package. The enhanced plan's M4 (Engineering Hygiene & Portability) is a different, proposed milestone and has not been accepted by this decision. No tag or release followed.

## Handoff, index, and pending work

**Handoff:** [`HANDOFF.md`](../HANDOFF.md) points to record `2026-12-04T044026Z-5b54368`. It records the pre-publication commit `5b54368` and was published at `1ba897a`.

**Indexes at the observed baseline:** Claude’s refreshed document index at `1ba897a` contains 104 Markdown documents and 892 sections. The retained code index at `2695ca5` covers 118 product Python paths with identical content at `1ba897a`. The old 34-document store was retired. The dated reconciliation is newer than that corpus.

**Owner decision pending:** The [dated upgrade-plan reconciliation](plans/CC_Loto_ENHANCED_UPGRADE_PLAN_v.2_2026-12-04.md) proposes an implementation baseline and order. The existing product plan remains the designated authority pending the owner’s decision. Separate follow-ups include the handoff timestamp label, two previously reported broken links and 20 structural warnings, and owner publication choices for `DATA.csv`, audit working files, vendor repositories and local coordination records.
