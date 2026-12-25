# Documentation index

This register covers the tracked Markdown documents under `docs/`. When you add a
document there, add it to this index with its purpose, status and navigation review date.

- [Tools inventory](../tools/README.md) lists each script's purpose, support status and invocation.

**Status.** Living documents are maintained references or record decisions in use.
Dated snapshots describe a specific baseline or measurement. Historical documents
preserve earlier work and its evidence.

**Navigation reviewed** records the UTC date when the title, link, purpose and status
were checked for this register. Substantive review dates record when a document's
technical content was checked against the project. The two dates are maintained separately.

## Guides and references

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [AS-IS.md](AS-IS.md) | Maintained current-state record with observations from 2026-12-04. | Snapshot (dated) | 2026-12-24 |
| [INDEX.md](INDEX.md) | Find repository documentation by purpose and status. | Living | 2026-12-24 |
| [PROGRESS.md](PROGRESS.md) | Track completion of the earlier TDD implementation plan. | Historical | 2026-12-24 |
| [ROADMAP.md](ROADMAP.md) | Prioritized critique and roadmap based on the 2026-06-29 source review. | Snapshot (dated) | 2026-12-24 |
| [SRS.md](SRS.md) | Specify the system's interfaces, functional requirements and quality requirements. | Living | 2026-12-24 |
| [User_manual.md](User_manual.md) | Operate forecasting, backtesting and optimization from the CLI or GUI. | Living | 2026-12-24 |
| [architectural_and_functional_analysis.md](architectural_and_functional_analysis.md) | Explain the pipeline and its components as analyzed on 2026-06-29. | Snapshot (dated) | 2026-12-24 |
| [architecture.md](architecture.md) | Orient readers to the package layout, pipeline stages and data flow. | Living | 2026-12-24 |
| [detector_power.md](detector_power.md) | Report planted-signal detector experiments from 2026-12-12 and 2026-12-13. | Snapshot (dated) | 2026-12-24 |
| [installation_guide.md](installation_guide.md) | Set up the package and optional runtimes for the supported workflows. | Living | 2026-12-24 |
| [statgrid_schema.md](statgrid_schema.md) | Describe StatGrid export and merged database formats. | Living | 2026-12-24 |
| [visualization_guide.md](visualization_guide.md) | Read and use the project's visualizations. | Living | 2026-12-24 |

### Substantive reviews

| Document | Substantive review (UTC) | Basis |
| --- | --- | --- |
| `architecture.md` | Not established | The recorded December changes cover individual topics. |
| `SRS.md` | 2026-06-29 | The source baseline recorded in the document header. |

To clear a document's freshness notice, review its technical content against the
current project, make any corrections, and record the actual UTC review date
(`YYYY-MM-DD`) and its basis in that document's row above. Changing a navigation
review date has no effect on freshness.

CI posts an advisory notice at **10 qualifying commits** after a document's
review date. It uses each commit's committer date in UTC and counts only later
calendar days. It follows the first-parent history and compares each merge to
its first parent. A commit counts at most once.

Qualifying changes affect tracked Python files under `src/`. Non-whitespace
additions, deletions and edits count, including comment changes. The check
ignores whitespace within lines, blank lines, and in-scope moves whose normalized
contents match. A move into or out of the eligible paths counts because it
changes the production scope. Missing, invalid or future dates and shallow
history produce an advisory diagnostic. From a checkout with full history, run
`python tools/ci/check_docs_freshness.py` at the repository root.

## Decisions

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [U2-walk-forward.md](decisions/U2-walk-forward.md) | Record walk-forward evaluation, compatibility and restart decisions. | Living | 2026-12-24 |
| [U6-strategy-stability.md](decisions/U6-strategy-stability.md) | Record historical strategy evaluation decisions and their evidence. | Living | 2026-12-24 |
| [owner-decisions-2026-12.md](decisions/owner-decisions-2026-12.md) | Collect owner decisions on evaluation, dependencies and hosted tests made on 9–12 December 2026. | Living | 2026-12-24 |

## Plans

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [CC_Loto_Codebase_Audit_Plan.md](plans/CC_Loto_Codebase_Audit_Plan.md) | Define the scope, tasks and gates of the completed as-is audit. | Historical | 2026-12-24 |
| [CC_Loto_ENHANCED_UPGRADE_PLAN.md](plans/CC_Loto_ENHANCED_UPGRADE_PLAN.md) | Owner-designated product upgrade plan with a `Proposed` document header. | Living | 2026-12-24 |
| [CC_Loto_ENHANCED_UPGRADE_PLAN_v.2_2026-12-04.md](plans/CC_Loto_ENHANCED_UPGRADE_PLAN_v.2_2026-12-04.md) | Propose an implementation baseline and sequence in the 2026-12-04 reconciliation. | Snapshot (dated) | 2026-12-24 |
| [CC_Loto_PROJECT_UPGRADE_PLAN.md](plans/CC_Loto_PROJECT_UPGRADE_PLAN.md) | Preserve the earlier project critique and proposed upgrades. | Historical | 2026-12-24 |
| [GUI_PLAN.md](plans/GUI_PLAN.md) | Record the original Streamlit core workflow plan. | Historical | 2026-12-24 |
| [GUI_PLAN_V2.md](plans/GUI_PLAN_V2.md) | Record the proposed extensions to the Streamlit workflow. | Historical | 2026-12-24 |
| [TDD_PLAN.md](plans/TDD_PLAN.md) | Record the earlier test-driven implementation plan and its acceptance criteria. | Historical | 2026-12-24 |

## Historical audit appendix

The November 2026 audit documents describe the owner-accepted audit baseline. The
finding resolution register tracks later changes. Non-Markdown evidence is kept
alongside the records under `audit/`, `audit/diagrams/`, `audit/evidence/` and
`audit/working/`.

### Published audit documents

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [As-is audit](audit/AS-IS.md) | Describe the repository and runtime observed at the audit baseline. | Historical | 2026-12-24 |
| [Architecture and functional analysis](audit/Architectural_&_Functional_Analysis.md) | Reconstruct the components and behavior at the audit baseline. | Historical | 2026-12-24 |
| [Audit findings](audit/Notes.md) | List assessed findings, affected areas and evidence. | Historical | 2026-12-24 |
| [Audit index](audit/README.md) | Navigate the accepted audit and its evidence. | Historical | 2026-12-24 |
| [Reconstructed requirements](audit/Software_requirement_specification.md) | Record requirements reconstructed from the audited source. | Historical | 2026-12-24 |
| [Audited user manual](audit/User_manual.md) | Describe the user workflows observed during the audit. | Historical | 2026-12-24 |
| [Audit glossary](audit/glossary.md) | Define terms shared by the audit documents. | Historical | 2026-12-24 |

### Diagrams and drafts

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [D-01](audit/diagrams/D-01.md) | Map the repository by topic. | Historical | 2026-12-24 |
| [D-02](audit/diagrams/D-02.md) | Annotate the repository folder layout. | Historical | 2026-12-24 |
| [D-03](audit/diagrams/D-03.md) | Show the system and its external context. | Historical | 2026-12-24 |
| [D-04](audit/diagrams/D-04.md) | Show components and direct import links. | Historical | 2026-12-24 |
| [D-05](audit/diagrams/D-05.md) | Describe selected module imports by component. | Historical | 2026-12-24 |
| [D-06](audit/diagrams/D-06.md) | Show user workflow sequences in the corrected render. | Historical | 2026-12-24 |
| [D-07](audit/diagrams/D-07.md) | Trace data flow and coercion points. | Historical | 2026-12-24 |
| [D-08](audit/diagrams/D-08.md) | Describe the audited data model. | Historical | 2026-12-24 |
| [D-09](audit/diagrams/D-09.md) | Map entry points to the main modules they reach. | Historical | 2026-12-24 |
| [D-10](audit/diagrams/D-10.md) | Map confirmed audit findings to affected areas. | Historical | 2026-12-24 |
| [Diagram register](audit/diagrams/diagram_register.md) | Record the audit diagram inventory and review status. | Historical | 2026-12-24 |
| [D-01 draft](audit/diagrams/drafts/D-01.md) | Preserve the draft repository mind map. | Historical | 2026-12-24 |
| [D-02 draft](audit/diagrams/drafts/D-02.md) | Preserve the draft annotated folder tree. | Historical | 2026-12-24 |
| [D-03 draft](audit/diagrams/drafts/D-03.md) | Preserve the draft system context diagram. | Historical | 2026-12-24 |
| [D-04 draft](audit/diagrams/drafts/D-04.md) | Preserve the draft component and import map. | Historical | 2026-12-24 |
| [D-05 draft](audit/diagrams/drafts/D-05.md) | Preserve the draft map of imports by component. | Historical | 2026-12-24 |
| [D-06 draft](audit/diagrams/drafts/D-06.md) | Preserve the draft workflow sequences. | Historical | 2026-12-24 |
| [D-07 draft](audit/diagrams/drafts/D-07.md) | Preserve the draft data flow and coercion diagram. | Historical | 2026-12-24 |
| [D-08 draft](audit/diagrams/drafts/D-08.md) | Preserve the draft data model. | Historical | 2026-12-24 |
| [D-09 draft](audit/diagrams/drafts/D-09.md) | Preserve the draft entry point and module map. | Historical | 2026-12-24 |
| [D-10 draft](audit/diagrams/drafts/D-10.md) | Preserve the provisional component map of findings. | Historical | 2026-12-24 |

### Runtime and rendering evidence

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [E7 runtime results](audit/evidence/E7_runtime_results.md) | Record results for the approved audit runtime checks. | Historical | 2026-12-24 |
| [E8 D-06 rerender result](audit/evidence/E8_D06_rerender_result.md) | Record the corrected sequence-diagram render. | Historical | 2026-12-24 |
| [E8 Mermaid render attempt](audit/evidence/E8_mermaid_render_attempt.md) | Record the Mermaid render attempt and outcomes. | Historical | 2026-12-24 |
| [G3 contract recheck result](audit/evidence/G3_contract_recheck_result.md) | Record the result of the audit contract recheck. | Historical | 2026-12-24 |
| [G3 runtime attempts](audit/evidence/G3_runtime_attempts.md) | Record runtime attempts supporting the G3 decision. | Historical | 2026-12-24 |

### Audit working records and dispositions

| Document | Purpose | Status | Navigation reviewed (UTC) |
| --- | --- | --- | --- |
| [D-04 visual pilot](audit/working/D04_visual_pilot_result.md) | Record the visual pilot for the component diagram. | Historical | 2026-12-24 |
| [E1 inventory status](audit/working/E1_summary.md) | Summarize progress on the repository inventory. | Historical | 2026-12-24 |
| [E3 architecture reconstruction](audit/working/E3_summary.md) | Summarize progress on reconstructing the architecture. | Historical | 2026-12-24 |
| [E4 workflow traces](audit/working/E4_workflows.md) | Trace the audited workflows from source. | Historical | 2026-12-24 |
| [E5 data integrity](audit/working/E5_data_integrity.md) | Review data integrity at the audit baseline. | Historical | 2026-12-24 |
| [E6 code health](audit/working/E6_health.md) | Record static code-health observations. | Historical | 2026-12-24 |
| [E8 D-06 rerender proposal](audit/working/E8_D06_rerender_proposal.md) | Specify the targeted sequence-diagram correction. | Historical | 2026-12-24 |
| [G1 Mermaid tool addendum](audit/working/G1_mermaid_render_conda_addendum.md) | Describe the audit environment for Mermaid rendering. | Historical | 2026-12-24 |
| [G3 contract recheck proposal](audit/working/G3_contract_recheck_proposal.md) | Propose the command-scoped Git trust recheck. | Historical | 2026-12-24 |
| [G4 owner decision](audit/working/G4_owner_decision.md) | Record owner acceptance of the bounded audit. | Historical | 2026-12-24 |
| [G4 owner review packet](audit/working/G4_owner_review.md) | Collect evidence presented to the owner at G4. | Historical | 2026-12-24 |
| [Draft findings](audit/working/Notes.draft.md) | Preserve the working draft of audit findings. | Historical | 2026-12-24 |
| [E0 audit baseline](audit/working/baseline.md) | Record the frozen audit evidence baseline. | Historical | 2026-12-24 |
| [E10 completion report](audit/working/completion_report.md) | Summarize the audit completion evidence for G4. | Historical | 2026-12-24 |
| [Cross-document consistency](audit/working/consistency_check.md) | Record consistency checks across the audit documents. | Historical | 2026-12-24 |
| [Component boundaries](audit/working/components.md) | Describe component boundaries inferred from source. | Historical | 2026-12-24 |
| [Finding resolution register](audit/working/current_resolution.md) | Track fixes and dispositions after the baseline audit. | Living | 2026-12-24 |
| [Data structures](audit/working/data_model.md) | Describe the main data structures inferred from source. | Historical | 2026-12-24 |
| [Design choices](audit/working/design_choices.md) | Record design choices visible in the audited source. | Historical | 2026-12-24 |
| [Repeated helpers](audit/working/duplicate_helpers.md) | Review repeated helper implementations. | Historical | 2026-12-24 |
| [Evidence recheck](audit/working/evidence_check.md) | Recheck the audit evidence against the baseline. | Historical | 2026-12-24 |
| [External interfaces](audit/working/external_interfaces.md) | Describe interfaces to external systems and tools. | Historical | 2026-12-24 |
| [Inventory summary](audit/working/inventory_summary.md) | Summarize the audited source inventory. | Historical | 2026-12-24 |
| [Open audit questions](audit/working/open_questions.md) | Record questions carried through the baseline audit. | Historical | 2026-12-24 |
| [Reverse-trace review](audit/working/orphan_list.md) | Record reverse-trace and orphan checks. | Historical | 2026-12-24 |
| [Audit progress log](audit/working/progress_log.md) | Trace audit activities and decisions over time. | Historical | 2026-12-24 |
| [Purpose and glossary draft](audit/working/purpose_and_glossary.md) | Preserve the working audit scope and terminology. | Historical | 2026-12-24 |
| [Readability review](audit/working/readability_check.md) | Record readability checks across the audit package. | Historical | 2026-12-24 |
| [G3 run plan v2](audit/working/run_plan_v2.md) | Record the revised command proposal for G3. | Historical | 2026-12-24 |
| [Independent second pass](audit/working/second_pass.md) | Record the audit's independent second verification method. | Historical | 2026-12-24 |
| [State effects](audit/working/state_effect_matrix.md) | Map workflows to shared state and persistent effects. | Historical | 2026-12-24 |
| [Synthetic workflow cases](audit/working/synthetic_workflow_cases.md) | Catalogue synthetic cases used in workflow review. | Historical | 2026-12-24 |
| [Audit toolbox](audit/working/tool_list.md) | Preserve the proposed tool list for G1. | Historical | 2026-12-24 |
