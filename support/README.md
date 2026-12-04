# CC_Loto support system

## Authority

- Product plan: `docs/plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md`
- Product documentation: `README.md (root product overview; docs/README.md is absent)`
- Support profile: `support/PROFILE.md`
- Repository: `https://github.com/nekiee13/CC_Loto` (`main`)

This index links authorities; it does not copy product requirements, backlog, progress, or
decisions. Product authority outranks support workflow where scopes conflict.

## Ownership

The human project owner approves gates, authority changes, destructive recovery, hosted-governance changes, tags, releases, and publication. Codex owns `AGENTS.md`, `.agents/`, and `CX_` records. Claude Code owns `CLAUDE.md`, `.claude/`, and `CC_` records. Coordination, support records, handoffs, schemas, templates, validators, and generated views are shared-neutral by contract. Each agent may inspect but must not edit or archive the other agent's owned infrastructure.

## Current records

- [Record classes](RECORD-KEEPING.md)
- [Current as-is state](../docs/AS-IS.md) ([support compatibility pointer](current-status.md))
- [Append-only event log](log.md)
- [Support decisions](decisions/README.md)
- [Support M4 evidence (frozen pre-decision)](milestones/M4_evidence_2026-12-04.md) and [owner sign-off](milestones/M4_decision_2026-12-04.md)
- [Areas for improvement](AFI.md)
- [Lessons learned](LESSONS-LEARNED.md)
- [Good practices](GOOD-PRACTICES.md)
- [Current handoff](../HANDOFF.md) and [immutable handoffs](../coordination/handoffs/README.md)
- [Coordination board](../coordination/BOARD.md)

## Existing decision authorities

- Product overview and native entry points: [root README](../README.md)
- Enhanced product plan (owner-designated product authority; its document header remains `Proposed`): [enhanced upgrade plan](../docs/plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md)
- Architecture and current-state authorities: [architecture](../docs/architecture.md), maintained [AS-IS](../docs/AS-IS.md), and [architectural and functional analysis](../docs/architectural_and_functional_analysis.md)
- Product progress and roadmap: [PROGRESS](../docs/PROGRESS.md) records the earlier TDD-plan scope and does not prove completion of the enhanced plan; [ROADMAP](../docs/ROADMAP.md) retains its own scope
- Hosted governance: [existing CI](../.github/workflows/ci.yml) is **integrate-existing-CI-only**; this support slice performs no hosted mutation
- Packaging authorities: [pyproject.toml](../pyproject.toml), [runtime requirements](../requirements.txt), and [locked requirements](../requirements.lock)
- Repository-scoped code and documentation indexing is owner-approved for token efficiency, subject to the scope, exclusions, freshness, and ownership rules in [PROFILE.md](PROFILE.md), [AGENTS.md](../AGENTS.md), and [CLAUDE.md](../CLAUDE.md). This README is clone-local navigation and does not itself create or refresh an index.
- Release/package status: release adapter is **inventory-only**. `git ls-remote --tags origin` exited `0` with no tag refs during packet preparation; release inventory was not rechecked for this status update, so this index makes no current release-count claim. Creating a tag or release remains an owner decision.

## Validation and exclusions

- Native validation entry point: `python run_tests.py --layer core-unit --pattern test*.py --verbosity 1; python run_tests.py --layer contract --pattern test*.py --verbosity 1; python run_tests.py --layer state-integrity --pattern test*.py --verbosity 1`
- Sensitive/product-data exclusions: secrets and machine-private paths; `DATA.csv` content; golden fixtures; model/output data, StatGrid, plots, caches, and generated artifacts per [PROFILE.md](PROFILE.md)

Skipped, unavailable, blocked, and not-run checks are never reported as passed.
