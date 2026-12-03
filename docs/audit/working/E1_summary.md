# Epic 1 inventory status

All counts are static at the frozen dirty-worktree baseline in `baseline.md`.

| Task | Status | Result / limit |
| --- | --- | --- |
| T1.1 file inventory | Done | 131 existing in-scope files; 0 unknown roles. See `../evidence/file_inventory.csv` and `inventory_summary.md`. |
| T1.2 symbol inventory | Done with definition limit | 110/110 approved Python files parsed, 0 errors; 1,219 module/class/function/method/uppercase-constant rows. Per-file counts in `../evidence/symbol_counts.csv`. jCodeMunch independently reports 1,276 symbols; its field/constant definition differs from this AST extract and the total is not reconciled, while module/class/function/method counts agree. |
| T1.3 entry points | Done, static | 74 manifest/main-block/root-shim entry records, including direct-run test modules. Exact flags are extracted where `argparse.add_argument` is visible; dynamic parsers remain for E4 review. See `../evidence/entry_points.csv`. |
| T1.4 dependencies | Done, static | 74 import/package rows from `pyproject.toml`, `requirements.txt`, `requirements.lock`, and AST imports. Legacy internal aliases and external model-source imports are separated. `typing_extensions` is a conditional undeclared import candidate; `packaging` is lock-only and used conditionally in a test. Neither is a confirmed defect. |
| T1.5 settings | Partial | 171 central constants, optimizer fields, and environment overrides listed with defaults, static readers, and preliminary effects in `../evidence/settings.csv`. Three environment overrides have directly reviewed effects. Most other effects remain inferred until E4; 0 absolute path literals found in AST. |
| T1.6 documentation | Done, static | 16 Markdown documents, 569 public class/function/method symbols, 157 docstrings (27.6%), 0 TODO/FIXME/HACK comment markers. See `doc_inventory_summary.md`. |
| T1.7 tests | Done, static | 66 test/helper files, 231 named test functions/methods, 0 skip decorators or commented-out test definitions. Two product modules have no direct static test mapping; workflow/dynamic coverage is unresolved. See `test_inventory_summary.md`. |
| T1.8 first diagrams | Partial | D-01 mind map and D-02 annotated tree drafted with date. D-02 is plain text; D-01 Mermaid syntax has not been rendered because no local Mermaid tool is installed. |

Index checks: jCodeMunch covered all 110 allowed Python paths with zero discovery skips.
jDocMunch covered 16 live allowed Markdown paths; 549 nonempty sections passed a live-byte check
with 0 drift/missing/errors, while 16 empty byte-range headings were skipped by the tool.
All 126 indexed source hashes were rechecked with 0 mismatches. The indexes remain navigation
aids; claims require current-file evidence. No product command has been run.
