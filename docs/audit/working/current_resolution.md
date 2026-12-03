# Audit finding resolution register (working)

This register reconciles the owner-accepted bounded audit in `../Notes.md` (baseline
`bda0db3`, 2026-11-15) with published `main` at
`6b311ecee10ca815cbf890a0023b57377a6b410b`. The original audit finding
resolution boundary remains published `8490e7041feb45a370ca23140f37f026d808b4db`.
This register does not rewrite the historical audit finding classifications. A staged
change or review request is **not** a closed finding. Git publication and Claude's
required review remain separate evidence gates. No product input content is included.
`86241f8` (F-011) and `4861d13` (F-012) are published and closed. Hosted CI
run `46543154108` succeeded; Claude independently confirmed the live tip,
published blobs and all CI jobs in `CC_20261201T003604Z_f011-f012-push-confirmed`
and `CC_20261201T003605Z_f011-f012-ci-confirmed`.
`CC_20261130T235010Z_owner-decisions-relay` records the owner's authorization
for the product-code/documentation slices. The serialized fixes through NF-2
are now published. Codex executes approved pushes;
each publication decision remains with the owner.

| Finding | Current disposition | Evidence and remaining gate |
| --- | --- | --- |
| F-001 | Resolved and published | Commit `9292b91` corrects the packaging and requirements description in `docs/architecture.md`. Claude independently confirmed the published blob, live tip and all four successful hosted CI jobs in `CC_20261201T143500Z_f001-f002-publication-confirmed`. |
| F-002 | Resolved and published | The same published architecture commit describes the default data path and `DYNAMIX_DATA_FILE` override. Claude confirmed publication and CI in the F-001 record. |
| F-003 | Resolved in published documentation | `c9a6586` replaced the old `docs/AS-IS.md` snapshot. The maintained page no longer describes the obsolete root-orchestrator bootstrap. Its handoff and index paragraphs have later drift and require separate status maintenance; that does not reopen F-003's original claim. |
| F-004 | Rejected at audit baseline | The old test count was explicitly dated; `docs/audit/Notes.md` retained the false-alarm rationale. No fix is due. |
| F-005 | Resolved and published | Synthetic baseline check reduced two date rows to one. Owner Q-03 requires stop and report. Commit `8e3db84` enforces that rule; Claude verified the commit, independently confirmed publication in `CC_20261201T010243Z_f005-f006-publication-confirmed`, and confirmed all four hosted CI jobs succeeded in `CC_20261201T010244Z_f005-f006-ci-confirmed`. Owner-awareness notes N-F005-1 and N-F005-2 remain recorded. |
| F-006 | Resolved and published | Synthetic baseline check reduced two TS rows to one. The same published Q-03 slice rejects missing, malformed, or non-finite source TS cells before row removal. Claude confirmed publication and hosted CI in the F-005 records. |
| F-007 | Resolved and published | Audit synthetic S07 showed malformed integer fields becoming zero. Owner Q-04 requires file, row, column and value. Commit `a5d8a74` validates StatGrid integer fields before coercion, was independently reviewed and published, and passed hosted CI run `46546833422`. Claude confirmed the published blobs, live tip and all four CI jobs in `CC_20261201T004533Z_f007-publication-confirmed`. Mixed-version shards may now stop loading rather than fill missing fields with zero; this is an owner-awareness note, not a remaining F-007 gate. |
| F-008 | Resolved and published | Claude verified commit `88be2ee` before publication and independently confirmed the six published blobs, live tip and all four successful hosted CI jobs in `CC_20261201T141751Z_f008-publication-confirmed`. The owner accepted the location-only checkpoint boundary and its residual inability to authenticate bytes planted inside an allowed directory in `CC_20261130T235911Z_owner-f008-q06-decisions`. |
| F-009 | Resolved and published | The owner's T1+ positional integer truth bounds and P2 non-finite prediction skip/count/report decision are recorded in `CC_20261130T235911Z_owner-f008-q06-decisions`. Commit `4c1255c` has the 17-path reviewed tree `fd3acee3`: historical CSV and StatGrid truth validation, forecast filtering and diagnostics, direct caller and optimizer guards, controlled SRS wording, and synthetic tests/fixtures. It preserves the `export_mode="forecast"` unknown-truth zero placeholder with zero hit/error. Claude accepted the staged tree, verified the committed object, and independently confirmed the published blobs, live tip and all four successful hosted CI jobs in `CC_20261201T184600Z_f009-publication-confirmed`. Older StatGrid exports with non-finite predictions now stop at load and need re-exporting; the owner was told before publication. |
| F-010 | Resolved and published | `c9c7993` replaced the yanked pandas lock pin; current `requirements.lock` has `pandas==3.0.5`. Its independent review and publication were completed before this goal. |
| F-011 | Resolved and published | Windows integration guard now uses a normalized relative path. Commit `86241f8` was independently reviewed and published; Claude confirmed the published blob and successful hosted CI in `CC_20261201T003604Z_f011-f012-push-confirmed` and `CC_20261201T003605Z_f011-f012-ci-confirmed`. |
| F-012 | Resolved and published | The webapp closes the parent-held `job.log` handle when a completed process is observed. Commit `4861d13` was independently reviewed and published; Claude confirmed the published blob and successful hosted CI in the same post-push records. |

## New candidate outside the original audit register

NF-1 was a confirmed defect outside F-001–F-012: an explicitly configured,
missing `DYNAMIX_DATA_FILE` silently fell back to another `DATA.csv`. It is
resolved by published commit `d6c44e2`, with Claude's publication confirmation
in `CC_20261201T165100Z_nf1-publication-confirmed`.

NF-2: a scratch program-writer/loader probe against published baseline
`ce46028` reproduced loss of `rounding_ids` in `--statgrid-dedupe` output.
`dedupe_candidate_grid_rows` reduced two same-value rounding rows to one carrying
`rounding_ids`, but `CandidateGridExporter.flush` used a fixed CSV column list
without `rounding_ids`. A second published-baseline probe confirmed both the
generated `schema.json` column list and gzip CSV header omit that field.
`load_statgrid_run` then loaded one row rather than
re-expanding to two. The same probe reproduced on the local staged F-007 loader.
This is a confirmed opt-in defect outside F-001–F-012. The owner included it
in the audit goal in `CC_20261201T001337Z_owner-serialize-nf2`. The scratch
probe used no owner data or product output. NF-2 is resolved and published as
commit `8490e70` on `4c1255c`, with the three-file reviewed tree `dd1de71c`.
It retains `rounding_ids` in the writer schema and shard, checks old ambiguous
v1.1 exports, and tests the writer-to-loader round trip. Default and optional
suites passed 217/252 tests respectively. Claude accepted the full staged tree,
verified the committed object, and independently confirmed the live tip,
published blobs and all four successful hosted CI jobs in
`CC_20261201T194947Z_nf2-publication-confirmed`. Older deduped exports that
lost rounding ids need re-exporting; the owner was told before publication.

The NF-1 fix is resolved and published as `d6c44e2` on `9292b91`, with tree
`eda510d2`, limited to `src/dynamix/data_utils.py` and synthetic
`test_data_utils.py` cases. Focused validation passed 14 tests; the default
suite passed 204 tests with 5 skips. Claude accepted the staged tree and
verified the committed object before publication; its independent post-push
confirmation in `CC_20261201T165100Z_nf1-publication-confirmed` verifies the
published blobs, live tip and all four successful hosted CI jobs.

All original confirmed findings and the owner-accepted F-008/F-009 and NF-1/NF-2
follow-ups are resolved or, for rejected F-004, explicitly dispositioned. The
audit's Q-07 certification scope is owner-decided; local execution evidence
is complete and Claude independently fact-checked it in
`CC_20261203T041805Z_q07-terminal-factcheck`, separate from a code
finding. The Windows runtime import fix (`da3f4ee`),
eight-model optional tests (`27cab9a`), installation guidance (`06e6ece`),
model dependency extra (`ff6c6d1`), and documentation correction (`2695ca5`)
are published after the finding boundary. Hosted CI run `46779259354` succeeded
in all four jobs at `2695ca5`; Claude independently confirmed the published
tree and CI in `CC_20261202T163250Z_models-extra-publication-confirmed`.
The separate Claude guidance correction N-RT-2 was published as `6b311ec`
without a product-code change. Hosted CI run `47206432226` succeeded in all
four jobs; Claude independently confirmed the published blob, tree and CI in
`CC_20261203T213001Z_nrt2-publication-confirmed`.
The synthetic CLI, GUI, complete checkpoint-resumed backtest and StatGrid,
report, and three-optimizer ticket forecast gates passed locally. A subsequent
owner `DATA.csv` batch gate passed on a corrected repeat, with the input
unchanged. The first checker falsely failed because it expected the
single-target CLI heading in batch mode; its discarded output does not prove
a result. Claude classified the corrected fresh second run as non-blocking
owner-awareness note N-Q7-1. `open_questions.md` records the execution evidence
and limitations without owner-data content. These results establish execution,
not forecast quality or M4 acceptance. Audit-material publication remains a
separate owner decision.

## Publication and completion boundary

The owner serialized the changes in
`CC_20261201T001337Z_owner-serialize-nf2`: F-007, F-005/F-006, F-008,
F-001/F-002, NF-1, F-009, then NF-2. The published slices were committed on the live tip,
with Claude's committed-object review before the next slice starts. Earlier
temporary integration trees on superseded parents are preparation only.

Each accepted isolated tree was integrated against the then-published tip,
validated at the required scope, independently reviewed as an exact committed
object, and published under the owner-directed workflow. The code index
`local/2695ca5-37817e08` was built from a clean detached `2695ca5` workspace
and independently checked against all 118 tracked Python paths; it is current
for code because `6b311ec` changed only `CLAUDE.md`. The document index
`local/CC_Loto_docs_6b311ec` is SHA-certified at the published tip and covers
the accepted 34 tracked documents. Claude removed both older stores and their
old workspaces under the reviewed exact-target cleanup and released its
INDEX-REFRESH claim in `CC_20261203T214043Z_index-refresh-closure`; Codex
independently verified the post-delete state. Neither index includes the
audit publication packet under `docs/audit/`; both indexes predate its
publication and retain their stated scopes. `DATA.csv`, the generated
coordination board, vendor repositories and pre-existing untracked coordination
material remain outside these audit slices. The original audit finding resolution
work was complete at published `8490e70` after Claude's independent NF-2
confirmation; Q-07 execution at `2695ca5` (with product code unchanged at
`6b311ec`) received Claude's independent fact-check in
`CC_20261203T041805Z_q07-terminal-factcheck`. The owner authorized this
register's publication with the bounded audit as input to the coming upgrade-plan
work. Claude's staged-tree review identified the publication-status wording
corrected here in `CC_20261203T221050Z_audit-publication-staged-verdict`.
The cited coordination records remain local provenance outside this packet.
Audit publication is not M4 acceptance.
