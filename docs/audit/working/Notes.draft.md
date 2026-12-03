# Audit findings — draft

How to read this: findings describe evidence at **B-20261115-1345**, HEAD `bda0db3cf913207c254064b0681f7f309a536ec6`. **Confirmed** means the stated behavior or drift was independently observed; it does not by itself establish a breached product requirement. Severity describes likely impact if the affected path is used; confidence describes evidence strength. The shared [glossary](purpose_and_glossary.md#shared-glossary) supplies domain terms. This draft is not the final E9 deliverable.

## Most urgent confirmed findings

Only **nine** findings meet the current Confirmed bar; a tenth is not manufactured to fill the plan's top-ten slot. Order is provisional until E10 second-pass review.

| Priority | ID | Finding | Severity | Confidence | Status | Evidence |
|---:|---|---|---|---|---|---|
| 1 | F-010 | Lock pins a yanked pandas release; pip reported datetime-related segfault risk, with no crash observed. | High | High | Confirmed warning | `requirements.lock:10-12 @ B-20261115-1345`; `evidence/E7_runtime_results.md` |
| 2 | F-012 | A finished web job leaves its log handle open on Windows; the test's temporary-file cleanup errored twice. | Medium | High | Confirmed error | `src/dynamix/webapp/runner.py:113-158 @ B-20261115-1345`; `evidence/E7_runtime_results.md` |
| 3 | F-011 | The native integration guard rejects two `sys.path.insert` calls in the core module. | Medium | High | Confirmed failure | `src/dynamix/dynamix_core.py:210-219 @ B-20261115-1345`; `evidence/E7_runtime_results.md` |
| 4 | F-005 | An invalid date row disappears from the loader without a dropped-row count. | Medium | High | Confirmed behavior; requirement impact open | `src/dynamix/data_utils.py:175-188 @ B-20261115-1345`; `evidence/E7_runtime_results.md` S02 |
| 5 | F-006 | An all-invalid series row disappears before the event-mode dropped-row count. | Medium | High | Confirmed behavior; requirement impact open | `src/dynamix/data_utils.py:252-271 @ B-20261115-1345`; `evidence/E7_runtime_results.md` S05 |
| 6 | F-007 | A malformed integer grid field becomes zero, losing the distinction from a real zero. | Medium | High | Confirmed behavior; requirement impact open | `opt/opt_data.py:118-143 @ B-20261115-1345`; `evidence/E7_runtime_results.md` S07 |
| 7 | F-001 | Architecture document still states that packaging and requirements files are absent. | Low | High | Confirmed drift | `docs/architecture.md:6-7`, `pyproject.toml:5-10`, `requirements.txt:1-16 @ B-20261115-1345` |
| 8 | F-002 | Architecture document presents the default data path as fixed despite an environment override. | Low | High | Confirmed drift | `docs/architecture.md:10`, `src/dynamix/constants.py:73-75 @ B-20261115-1345` |
| 9 | F-003 | The older AS-IS document describes root orchestrator bootstrap/import steps that the current shim does not perform. | Low | High | Confirmed historical drift | `docs/AS-IS.md:15-17`, `orchestrator.py:1-16 @ B-20261115-1345` |

The aggregate test result is **failed** (191 tests, two failures, one error, six skips). The earlier isolated contract failure stemmed from Git refusing repository ownership inside a subprocess; the approved command-scoped recheck **passed** (31 tests, exit 0). The aggregate was not rerun (`evidence/E7_runtime_results.md`, `evidence/G3_contract_recheck_result.md`). The environmental failure is a historical test-state limit, not an additional product finding.

## Finding cards

| ID | Category / affected component | Effect | Suggested action for owner review | Effort |
|---|---|---|---|
| F-010 | Dependency / install | A locked install selects a release withdrawn for reported crash risk. | Review a replacement pin and run the full native suite before accepting it. | Medium |
| F-012 | Runtime / webapp runner | A completed job can retain a file handle; Windows cleanup fails. | Close the handle on normal completion and verify process lifecycle. | Small |
| F-011 | Contract / forecast core | Native integration guard fails; source path is manually inserted. | Review import arrangement against the package contract. | Medium |
| F-005 | Data intake / loader | Silent row loss can change training history. | Decide whether invalid dates should fail or be counted and surfaced. | Small |
| F-006 | Data intake / loader | Reported drop count can omit a removed series row. | Define accounting contract, then count before filtering. | Small |
| F-007 | StatGrid intake / optimizer | Corrupt numeric input can be treated as valid zero. | Define strictness and add row-level error or exclusion. | Small |
| F-001 | Documentation / architecture | Reader may believe install packaging is absent. | Refresh the architecture snapshot from current manifest. | Small |
| F-002 | Documentation / architecture | Reader may miss the data-path override. | Document default and environment override. | Small |
| F-003 | Documentation / AS-IS | Reader may follow obsolete bootstrap mechanics. | Keep its date clear or replace with a new current snapshot. | Small |

All nine cards are **Confirmed** at the scope stated in the priority table. Their evidence is in that table and `evidence/evidence_register.csv`; no product change is authorized by this audit. Proposed actions are audit recommendations, not a new requirement.

## Candidates and rejected items

| ID | Status | Reason |
|---|---|---|
| F-008 | Candidate | Checkpoint/optimizer state uses pickle (`src/dynamix/stat.py:651-662`, `opt/opt_state.py:65-67 @ B-20261115-1345`). The risk depends on whether untrusted artifacts can enter this path; the trust contract is unresolved. |
| F-009 | Candidate, static only | Invalid truth and non-finite prediction appear able to round to zero and credit a hit (`src/dynamix/candidate_grid.py:294-316 @ B-20261115-1345`). It was absent from the approved nine-case runtime script and lacks a numeric oracle. |
| F-004 | Rejected | `docs/AS-IS.md:1-4,19-21 @ B-20261115-1345` explicitly dates its old 51/52 test count to 2026-06-29. It does not assert the current test count. |
| Dead-file candidate | Rejected | Seven no-import-path modules are package markers or direct tools (`working/E6_health.md`, `evidence/static_reachability.csv`). |
| `_repo_root` copies | Rejected as exact duplicate | Webapp variant intentionally differs in depth/fallback (`working/duplicate_helpers.md`). |

## Quick wins and open decisions

The smallest confirmed fixes are F-012's normal-completion close and the three documentation updates. Each requires its own product or documentation change authorization and relevant regression checks. F-005 to F-007 need an owner decision on invalid-input handling before behavior changes; F-010 needs a dependency update decision. A fix order beyond the evidence-based priority table is **Proposed**.

Open questions: Is imported checkpoint/state data trusted? Should malformed dates, series rows, and grid integers fail or be counted and skipped? Is a zero truth ever valid in a candidate grid? What runtime environment and model families must be certified? See `working/open_questions.md` for the audit log.

## D-10 findings map

D-10 has a validated current-evidence version in `diagrams/D-10.md`. Its map excludes rejected F-004 and distinguishes candidate F-008/F-009. Recheck the counts after E10 second-pass classification before embedding in the final Notes document.
