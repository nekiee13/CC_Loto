# CC_Loto as-is state

This is the maintained current-state record for the repository. It describes observed facts, inferences, and unknowns; product requirements remain in the [enhanced upgrade plan](plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md), whose header is still `Proposed`. Reconcile this page with live Git and validation whenever an operational handoff is published. The [support status path](../support/current-status.md) is a pointer to this page, not a second status record.

**Observed baseline:** 2026-11-29, after local commit `2493209`. At the observation, `main` was one commit ahead of live `origin/main` (`9f17a341d87190a21b7ace51e6c7868ffee19327`); cached divergence was `1 0`, with nothing staged. The working tree separately contained the owner-edited `DATA.csv`, generated coordination state, and untracked audit, vendor, and coordination material. Those items are outside this document change. Recheck live Git before treating this snapshot as current.

The former 2026-06-29 AS-IS snapshot is preserved in Git at `9f17a34:docs/AS-IS.md`. References to its Python 3.14 environment and 51-of-52 test count in older plans describe that dated snapshot, not today's repository.

## Repository and product

**Observed:** The published tree contains 168 tracked files, including 114 Python files. [`pyproject.toml`](../pyproject.toml) defines the installable `dynamix-lottery` package, version `0.1.0`, Python `>=3.11`, five console entry points, `dynamix` under `src/`, and `opt` at the repository root. Root entry-point files are thin shims. [`run_tests.py`](../run_tests.py) has core-unit, contract, optimization-core, state-integrity, integration, webapp, and optional layers; the optional layer is excluded from its default aggregate.

**Observed in source:** The package has CSV intake, forecasting, backtest/StatGrid export, optimization, checkpoint reporting, and Tk/Streamlit entry points. The [root README](../README.md) and [architecture](architecture.md) provide scope-specific detail. **Unknown:** current real-input forecast quality, full optional-model behavior, and end-to-end production readiness; these have not been established by this status update. `DATA.csv` contents remain outside support records and indexes.

## Validation and hosted CI

**Observed:** This documentation candidate ran the native core-unit, contract, and state-integrity layers with the project Conda interpreter. All exited `0`: 42/42, 31/31, and 3/3 tests passed. The core and contract runs reported a PyTorch-not-installed fail-soft warning. The fast support aggregate also exited `0`: coordination 0 errors/0 warnings, handoff 0 validation errors, four schemas parsed, and the focused support contract passed; optional and hosted CI were `not-run` in that local check. The full default native aggregate and optional layer were not run for this update. The earlier status slice's exact local validation commands remain in commit `2493209`'s `support/current-status.md` blob.

**Observed:** [Hosted CI run 46293205397](https://github.com/nekiee13/CC_Loto/actions/runs/46293205397) at published tip `9f17a34` completed with `failure`. Python 3.11 core and Python 3.12 lockfile-install jobs passed. Python 3.12 core and optional-deps jobs failed in `test_milp_falls_back_when_pulp_missing`: the unpinned MILP extra resolved PuLP 4.3.1, and the code's `LpVariable(..., cat=...)` call raised `TypeError`. The lockfile pins PuLP 3.3.2. All 11 main-branch CI runs from `c9c7993` through `9f17a34` failed; the first and last have the same failing-job pattern. The last successful main run was `bda0db3` on 2026-07-20. The PuLP compatibility issue remains open.

**Observed:** Support M4 is closed. The enhanced plan's M4 (Engineering Hygiene & Portability) is a different, proposed milestone. Recent slice reviews do not supply the aggregate validation, rollback evidence, and explicit owner decision needed for support M4 acceptance.

## Handoff, index, and pending work

**Observed:** [`HANDOFF.md`](../HANDOFF.md) points to immutable record `2026-11-29T144614Z-229a47f`, published in `a5f9198`. It records a pre-publication baseline and is historical relative to the observed Git tip. The handoff pointer and [coordination board](../coordination/BOARD.md) must be checked against live Git and messages at session start.

**Observed:** Claude-owned code and document indexes were built on 2026-11-15 and are stale for this baseline. A separately claimed clean-tip refresh is pending. The document index must include this maintained AS-IS page after its private-path-free publication. `DATA.csv`, golden data, generated views, and machine-private values remain excluded.

**Open:** Disposition the PuLP CI failure and the handoff timestamp-label wording issue (R1) in bounded reviews. The owner-edited `DATA.csv`, untracked audit material, vendor repositories, and coordination records need separate publication decisions. No product-data or optional-model result is implied by this page.
