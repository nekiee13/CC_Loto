# CC_Loto current support status

- Observed at UTC: `2026-11-28T17:00:36Z`
- Branch and HEAD: `main` at `c9c799383430e11b447ee23fc0d2d134667c15cb`.
- Live upstream: `origin/main` at the same commit, verified with `git -c safe.directory=F:/xPy/CC_Loto ls-remote origin refs/heads/main` (exit `0`). Cached divergence: `0 0`.
- Worktree: dirty with the earlier uncommitted repository layout and Codex guidance changes, coordination records, separate audit and vendor material, and an owner-updated `DATA.csv`.
- Support milestone: M4 remains closed. Claude's guidance alignment step was published at `843906eb3b01b4154110f089e29f553c7f8b1ca2`; each agent's own-side confirmation at the live tip is still pending, so the guidance pair is not yet confirmed synchronized.
- Product authority: `docs/plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md`; its `Proposed` header remains unchanged.

## Active work

The owner-requested layout moves five named plans into `docs/plans/`, the bootstrap handoff directory into `coordination/handoffs/`, and seven shared schemas and templates into the canonical `support/schemas/` and `support/templates/`. Related links, tools, and a focused contract test have matching working-tree changes. The historical layout claim was released after expiry. A new Codex claim, `LOTO-REPO-LAYOUT-FINALIZE-20261128`, covers exact layout review and F3/F4 preparation.

F1 (expired claim) and F2 (out-of-scope attribution) were dispositioned and acknowledged by Claude Code. The owner-supplied audit plan, `docs/audit/`, and owner-cloned `vendor/` are excluded from the layout slice. F3's content split is staged and independently confirmed: the layout-path reference in `AGENTS.md` is separate from its unstaged Codex guidance additions. F4's staged path/content review is accepted subject to one evidence-wording correction and a focused re-review; claim release and publication remain open.

The separate F-010 lockfile commit `c9c7993` was independently accepted and pushed by fast-forward to `origin/main`. Its clean-commit test counts and dirty-working-tree test counts are recorded in the immutable review exchange. The owner confirmed updating `DATA.csv`; it remains uncommitted and is excluded from the F-010 and layout scopes.

## Validation state

- `uv run --no-project --with PyYAML --with jsonschema python tools/support/agent_coord.py . --write-board` exited `0` with 0 errors and 0 warnings after the new claim.
- `git -c safe.directory=F:/xPy/CC_Loto diff --check` exited `0` before this status refresh.
- With output and model-cache paths outside the repository, the support aggregate exited `0`: coordination passed (0 errors, 0 warnings), handoff `not-configured`, four schemas parsed, and focused support contract passed. In the dirty working tree, the native core-unit, contract, and state-integrity layers exited `0`, `0`, and `0`: 42 passed, 31 passed, and 3 passed. Native logs report that PyTorch is absent and forecasting is disabled.
- Claude's independent clean export of staged tree `d7df2135aa5afcb3f85bd4ace19a384858964f09` passed coordination (0 errors, 0 warnings) and the support aggregate (exit `0`; handoff `not-configured`; optional and hosted CI `not-run`). Its native layers exited `0`, `0`, and `0`: core-unit 42 ran and passed; contract 31 ran, 29 passed and 2 skipped; state-integrity 3 ran and passed. Claude accepted path scope and layout content, with evidence wording correction required before commit. The revised staged tree still needs focused re-review.
- Optional and hosted CI checks for this layout slice are not run.

## Next action

Correct the staged evidence wording, send the new tree ID for Claude's focused re-review, then complete clean-tip closure before publication. Keep `DATA.csv`, `docs/audit/`, the audit plan, and `vendor/` outside the layout commit. Release the active layout claim and regenerate the board when the work is resolved. No M4 decision is implied.
