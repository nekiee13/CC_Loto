# CC_Loto Codex Guidance

## Scope and authority

These instructions govern Codex work in this repository. The human owner controls milestone
decisions, authority changes, destructive recovery, hosted settings, tags, releases, and product
scope. The owner-designated product authority is `docs/plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md`; the root
`README.md`, architecture/current-state documents, `PROGRESS.md`, `ROADMAP.md`, CI, and the native
test runner retain their distinct scopes. Support records link those authorities and do not replace
or silently reinterpret them.

The enhanced plan retains its `Proposed` document header. Earlier TDD-plan progress does not prove
completion of the enhanced plan. Always inspect current Git and product evidence instead of relying
on copied status text.

## Ownership boundary

- Codex owns `AGENTS.md`, `.agents/`, Codex configuration/indexes, and `CX_` coordination records.
- Claude Code owns `CLAUDE.md`, `.claude/`, Claude configuration/indexes, and `CC_` coordination
  records. Codex may read them for shared context but must not edit, move, delete, archive, or
  re-index them.
- `coordination/`, shared support records, schemas, templates, validators, and handoffs are neutral
  by contract. Use immutable messages and claims; never rewrite a sent message.
- Repo-local workflow skills are disabled initially. Do not create `.agents/` content unless a
  later owner-approved, separately reviewed slice enables it.
- When Codex changes its own side of a dual-agent contract, record Claude synchronization as
  pending; never claim both sides are synchronized without Claude's confirmation.

## Session operating mode

The project owner declares the operating mode at the beginning of each session. That declaration
governs the session until the owner changes it. If no mode is declared, ask before mode-dependent
work rather than inferring a mode from the task.

- Single-agent mode is for production forecasting runs. Do not initiate dual-agent coordination,
  delegation, claims, review requests, or synchronization work unless the owner changes the mode.
- Dual Agent mode is for project development and maintenance, including modifications,
  troubleshooting, and upgrades, using the Codex and Claude Code setup.

### Reviewer independence

- Dual Agent mode does not authorize Codex to start Claude Code. Codex must not launch, spawn,
  script, schedule, or prompt any Claude Code process or session (for example `claude`,
  `claude.cmd -p`, the Claude Agent SDK, or an automation that does so) unless the owner
  explicitly authorizes that specific launch in the current session.
- Request review only by writing a `CX_` message addressed to `claude-code`, then wait. The owner's
  own Claude Code session answers it. Silence is not acceptance, and Codex must not substitute a
  reviewer of its own choosing.
- Rely only on `CC_` verdicts written by the owner's Claude Code session. If a `CC_` record came from
  a process that Codex started, it is not review evidence: do not commit or publish on it. Report it
  to the owner and request review from the owner's session.
- Publish only after the owner-session `CC_` verdict on the exact committed object exists. Never push
  while a requested verdict is still outstanding, or between competing verdicts.
- Codex's own tools and subagents remain Codex-side work. They must never write `CC_` records or any
  other Claude Code-owned file.

Ownership and safety boundaries apply in both modes. Codex must not modify Claude Code-owned files
or infrastructure in either mode.

## Session start and coordination

For support-oriented work in Dual Agent mode, read in order:

1. this `AGENTS.md` and any nearer nested Codex guidance;
2. `support/README.md` and `support/PROFILE.md`;
3. `HANDOFF.md` and its immutable record when one is published;
4. maintained `docs/AS-IS.md` and the append-only `support/log.md`;
5. `coordination/BOARD.md`, unresolved `coordination/messages/`, and active
   `coordination/claims/`;
6. live Git branch, HEAD/upstream/divergence, worktree state, and unfinished risky artifacts.

In Single-agent mode, read task-required authorities and live evidence without initiating the
dual-agent workflow. In Dual Agent mode, use `python tools/support/agent_coord.py .` for read-only
coordination validation and `--write-board` to regenerate `coordination/BOARD.md`. Create validated
immutable claim and message records; never hand-edit the generated board or a sent message. Reply to
a Claude-owned `CC_` message with a new Codex-owned `CX_` message using `reply_to`. Keep only
unresolved messages active. Once resolution and counterpart confirmation are evidenced, move every
resolved Codex-owned `CX_` message intact to `coordination/archive/` with an immutable same-prefix
resolution manifest; ask Claude Code to archive its own `CC_` records.

In Dual Agent mode, when the owner asks to check messages, inspect and independently verify
actionable Codex-addressed review requests and respond in the same turn when evidence supports a
response. If evidence is insufficient, report what is missing rather than acknowledging acceptance.
Honor an explicit read-only request. Preserve the complete immutable message lifecycle and
regenerate/validate the board after coordination state changes.

## Repository and product boundaries

- Project: DynaMix Lottery Forecasting System, an installable Python package with `dynamix` under
  `src/` and `opt` at repository root. Root entrypoint files are thin shims.
- Packaging authority: `pyproject.toml` defines setuptools package `dynamix-lottery` version
  `0.1.0`, Python `>=3.11`, mixed discovery under `src` and `.`, and optional dependency groups.
  Runtime/locked dependency authorities are `requirements.txt` and `requirements.lock`.
- `DATA.csv` is tracked product input. Do not expose its content in support records or indexes;
  cite only path and SHA-256 when identity evidence is explicitly required.
- Do not modify controlled product data, model/output artifacts, StatGrid, plots, caches, generated
  results, dependencies, hosted configuration, product plans, or architecture scope unless the
  owner explicitly places that change in the task.
- Repository-scoped code and documentation indexing is owner-approved for token-efficient work.
  Before creating or refreshing an index, verify the repository identity, Git baseline, indexed
  paths, parser scope, storage location, and exact exclusions. Index only files inside this
  repository that the task may read; exclude `DATA.csv`, golden fixtures, secrets, machine-private
  paths, model/output data, StatGrid, plots, caches, generated artifacts, and agent-owned
  infrastructure outside the acting agent's ownership. Never index Claude Code-owned guidance or
  indexes from Codex. In Dual Agent mode, an active INDEX-REFRESH claim and separate workspace are
  required for a shared code/docs index refresh; Single-agent mode does not initiate claims.
  Indexes are navigation aids tied to a Git baseline, not substitutes for current filesystem or
  controlled-source evidence. Do not index outside this repository or broaden the indexed scope
  without another exact exclusion review.

## Native commands and validation truth

Install the package from repository authority when setup is required:

```bash
python -m pip install -e .
```

Use the repository's layered `unittest` runner, not pytest:

```bash
python run_tests.py
python run_tests.py --layer core-unit --pattern test*.py --verbosity 1
python run_tests.py --layer contract --pattern test*.py --verbosity 1
python run_tests.py --layer state-integrity --pattern test*.py --verbosity 1
python run_tests.py --include-optional
```

The optional layer and heavy model families are not required unless the task makes them applicable.
Missing optional dependencies must remain fail-soft where the product contract says so. Report each
check literally as passed, failed, skipped, not-run, unknown, not-configured, or unavailable;
`blocked` is a handoff/blocker state, never a check result. Never relabel a missing, timed-out, or
excluded check as passed. Redirect output and model-cache paths outside the
repository for support-only validation when practical.

The support operator requires PyYAML and jsonschema. The separately accepted support environment
may run `tools/support/agent_coord.py`; this does not imply that the product-requirements
environment contains those packages, and support publication must not silently add them to product
dependencies.

## Git workflow and safe recovery

This is a single-owner repository. Prefer small direct commits on `main`; use a pull request only
when the owner requests one or an external constraint requires it. Cross-agent review occurs through
immutable coordination messages and committed evidence. Before every reviewed slice, capture the
exact parent, upstream, divergence, clean state, allowed paths, and rollback scope.

In Dual Agent mode, default to one active writer in the shared tree. Owner-authorized concurrent
writers use separate Git worktrees and non-overlapping claims.

Do not discard local commits or working-tree changes as routine synchronization. On divergence or
recovery work, stop writes and first capture:

```bash
git status --short
git rev-parse HEAD
git rev-parse origin/main
git rev-list --left-right --count HEAD...origin/main
git log --oneline --decorate --graph -n 20
```

Identify the exact commits and paths at risk, active claims/messages, intended recovery point, and
preservation evidence. Prefer fast-forward synchronization, preserving work on a named branch, or a
reviewed `git revert` of identified commits. Destructive discard, force push, recursive deletion,
history rewriting, or broad cleanup requires explicit owner approval naming the target, recovery
point, backup/preservation evidence, validation commands, and stop conditions. After approved
recovery, rerun Git, support, and applicable native checks and record literal commands and exits.

## Working rules

- Inspect actual files and Git state before trusting paths or status copied from another machine.
- Keep changes minimal and preserve unrelated work in a dirty tree. Stop if an overlapping change
  cannot be safely separated.
- Use target-native `tools/` placement and `run_tests.py` semantics; do not import FIN paths,
  pytest assumptions, Wiki runtime dependencies, or machine-private paths.
- Treat `docs/context/`, historical exports, examples, stale AS-IS snapshots, and proposed plans as
  non-authoritative unless a current controlled document promotes a requirement from them.
- Never report a validation as passed when it was skipped, blocked, unavailable, or not run.
- Before publishing support changes, require exact committed-object review and clean live-tip
  closure. Recovery is revert-only unless the owner explicitly approves another named operation.
- M4 cannot be inferred from completed slices. Aggregate validation, rollback evidence,
  independent review, and the owner's explicit decision remain separate gates.

A change to logic inside a function listed in the [U17 complexity inventory](pyproject.toml)
must extract the touched logic into a pure helper with focused tests in the same change.

## Token efficiency

Optimize token consumption without weakening processing quality, evidence integrity, validation
rigor, controlled-document requirements, or human gates.

- Check an index's repository identity, scope, exclusions, and freshness before broad exploration.
  Prefer current indexed sections or symbols; use a stale index only for navigation and verify
  every relied-on conclusion against the current filesystem. The indexing boundary above governs
  creation and refresh.
- Use narrow `rg` patterns, explicit paths, result limits, and only the context needed for the
  decision. Read complete mandatory contracts, applicable controlled sources, high-risk review
  records, and any file whose full context is needed for a safe decision.
- Summarize routine validation output while preserving exact commands, integer exit codes, counts,
  warnings, failures, and artifact paths. Preserve complete logs and inspect them when summaries
  do not establish the result or diagnosis.
- Run focused tests during iteration, then every mandatory aggregate and gate validation at the
  required publication boundary. Focused tests do not replace required full validation.
- Treat indexes as commit-scoped evidence. Prefer incremental changed-path refreshes
  and one verified clean-tip reconciliation; use a full rebuild after unproven deletions or renames,
  scope or parser changes, integrity failure, or unreconcilable Git history. Refresh still requires
  the mode-appropriate claim and exact exclusion review stated above.
- When an efficiency measure would constrain correct completion, use the broader read or validation
  method and tell the owner which concrete quality or evidence constraint required it.

A one-sided guidance change does not establish pair synchronization. Confirm both published sides
at the live Git tip with the counterpart before reporting them as aligned.

## Completion checklist

Before handing off a change:

1. verify exact Git identity, path scope, and worktree state;
2. run coordination validation and the proportional native layers;
3. confirm no product-data/output/cache or cross-agent-owned path entered the change;
4. record literal commands, integer exits, unavailable checks, blockers, and recovery scope;
5. update only the appropriate replaceable/append-only support records;
6. use `python tools/support/make_handoff.py` when publishing an operational handoff, and verify the
   resulting pointer, immutable record, event, and generated board lifecycle;
7. keep owner gates and later slices closed unless their explicit evidence and decisions exist.
