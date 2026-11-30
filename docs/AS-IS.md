# CC_Loto as-is state

This is the maintained current-state record for the repository. It describes observed facts, inferences, and unknowns; product requirements remain in the [enhanced upgrade plan](plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md), whose header is still `Proposed`. Reconcile this page with live Git and validation whenever an operational handoff is published. The [support status path](../support/current-status.md) is a pointer to this page, not a second status record.

**Observed baseline:** 2026-11-30, after publication of `36366e4470e3e509c1343e3cb5a3a0011dd88db1`. Local `main` and `origin/main` matched with divergence `0 0`, and nothing was staged. The working tree separately contained the owner-edited `DATA.csv`, generated coordination state, and untracked audit, vendor, and coordination material. Those items are outside this document change. Recheck live Git before treating this snapshot as current.

The former 2026-06-29 AS-IS snapshot is preserved in Git at `9f17a34:docs/AS-IS.md`. References to its Python 3.14 environment and 51-of-52 test count in older plans describe that dated snapshot, not today's repository.

## Repository and product

**Observed:** The published tree contains 168 tracked files, including 114 Python files. [`pyproject.toml`](../pyproject.toml) defines the installable `dynamix-lottery` package, version `0.1.0`, Python `>=3.11`, five console entry points, `dynamix` under `src/`, and `opt` at the repository root. Root entry-point files are thin shims. [`run_tests.py`](../run_tests.py) has core-unit, contract, optimization-core, state-integrity, integration, webapp, and optional layers; the optional layer is excluded from its default aggregate.

**Observed in source:** The package has CSV intake, forecasting, backtest/StatGrid export, optimization, checkpoint reporting, and Tk/Streamlit entry points. The [root README](../README.md) and [architecture](architecture.md) provide scope-specific detail. **Unknown:** current real-input forecast quality, full optional-model behavior, and end-to-end production readiness; these have not been established by this status update. `DATA.csv` contents remain outside support records and indexes.

## Validation and hosted CI

**Observed locally for the PuLP dependency slice:** Native optimization-core, core-unit, contract, and state-integrity layers exited `0`: 27/27, 42/42, 31/31, and 3/3 tests passed. Core and contract reported a PyTorch-not-installed fail-soft warning. The fast support aggregate exited `0`: coordination 0 errors/0 warnings, handoff 0 validation errors, four schemas parsed, and the focused support contract passed; optional and hosted CI were `not-run` in that local check. The full default Windows run exited `1` after 191 tests, with one failure, one error, and five skips: the path-separator exclusion test (P1) and an open `job.log` during webapp test cleanup (P2). Both were independently identified as pre-existing relative to the dependency slice. The optional layer was not run locally for that slice.

**Observed in hosted CI:** [Run 46325991398](https://github.com/nekiee13/CC_Loto/actions/runs/46325991398) at published `36366e4` completed with `success` in all four jobs. Python 3.11 and 3.12 core jobs each ran 191 tests with five skips; the optional-deps job ran 226 tests with 36 skips; the Python 3.12 lockfile install and smoke import passed. The affected jobs installed PuLP 3.3.2 after `pyproject.toml` and `requirements.txt` constrained the MILP dependency to `pulp>=2.7,<4`; the lockfile already pinned 3.3.2. This resolves the hosted PuLP CI failure seen through `962e1c3`. It does not establish Windows P1/P2 success or fail-soft behavior in an environment that already has PuLP 4 installed.

**Observed:** Support M4 is closed. The enhanced plan's M4 (Engineering Hygiene & Portability) is a different, proposed milestone. Recent slice reviews do not supply the aggregate validation, rollback evidence, and explicit owner decision needed for support M4 acceptance.

## Handoff, index, and pending work

**Observed:** [`HANDOFF.md`](../HANDOFF.md) points to immutable record `2026-11-29T144614Z-229a47f`, published in `a5f9198`. It records a pre-publication baseline and is historical relative to the observed Git tip. The handoff pointer and [coordination board](../coordination/BOARD.md) must be checked against live Git and messages at session start.

**Observed:** Claude-owned code and document indexes were refreshed at published `c9a6586` on 2026-11-29. The document index is now stale after the later `CLAUDE.md` change and will also need this AS-IS update after publication. A separately claimed refresh is pending. `DATA.csv`, golden data, generated views, and machine-private values remain excluded.

**Open:** Resolve the Windows P1/P2 test failures, decide how to handle already-installed PuLP 4 at runtime, and disposition the handoff timestamp-label wording issue (R1) in separate bounded reviews. The owner-edited `DATA.csv`, untracked audit material, vendor repositories, and coordination records need separate publication decisions. No product-data or production forecast result is implied by this page.
