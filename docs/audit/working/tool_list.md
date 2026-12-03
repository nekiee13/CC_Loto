# E0 toolbox (draft for G1)

Checked on 2026-11-15 in the current Windows session. Listing an installed tool does not
authorize a product run or an install. No tool was installed for the audit.

| Tool | Version | Purpose | Status / fallback |
| --- | --- | --- | --- |
| Python | 3.13.13 | AST inspection and native runner | Available; project requires >=3.11. No audit venv exists yet. |
| pip | 26.0.1 | Optional isolated environment setup | Available; no install performed. |
| Git | 2.48.1.windows.1 | Baseline/history/status | Available. |
| ripgrep | 15.2.0 | Narrow current-filesystem searches | Available. |
| conda | 26.5.3 | Optional isolated environment | Available; a separate venv is also acceptable. |
| jCodeMunch MCP | Server version not exposed; index format v17 observed | Code symbol/navigation index | Tool available; no CC_Loto index. Existing indexed repo is `<unrelated-repo>`, outside scope and unused. Fallback: Python AST and narrow `rg`. |
| jDocMunch MCP | Server version not exposed; index format v3 observed | Document section/navigation index | Tool available; no CC_Loto index. Other repositories' indexes are outside scope and unused. Fallback: targeted current-file reads. |
| jDataMunch MCP | Server version not exposed | Nonsensitive tabular structure only | Tool available; `DATA.csv` and golden fixtures must never be indexed. Fallback: code-defined schema and synthetic data. |
| `ruff`, `vulture`, `radon`, `bandit`, `pydeps` | Not installed | Optional static analysis | Unavailable; use AST, current-source reading, and focused searches unless owner approves isolated installation. |
| `coverage` | Not installed as command | Optional coverage | Unavailable; static test map remains an estimate. Check an isolated environment at G3 if coverage is proposed. |
| Mermaid CLI (`mmdc`) | Not installed | Diagram rendering | Unavailable; use an approved Markdown preview or mark syntax not verified. |

Before any CC_Loto index creation or refresh, record the exact source root, Git identity, file
allowlist, parser scope, storage location, and exclusions in this audit. Exclude `DATA.csv`, golden
fixtures, secrets, machine-private paths, model/output data, StatGrid, plots, caches, generated
artifacts, `CLAUDE.md`/Claude infrastructure, and unrelated repositories. In this declared
Single-agent session, do not create dual-agent claims or synchronization records. An existing
index is usable as evidence only after identity, integrity, and live-worktree freshness checks.

Potential tools beyond the installed set require an exact G1 proposal and owner approval before
installation. A separate environment must stay outside the repository and must not change
`requirements.txt`, `requirements.lock`, or `pyproject.toml`.

## 2026-11-16 owner-selected environment addendum

The owner directed use of Conda and creation of `<project-conda-env>`. `conda create --prefix <project-conda-env> python=3.13 -y` exited `0` after sandbox escalation for the external path. The new environment reports Python `3.13.18` and pip `26.2.2`. No product dependencies or Mermaid CLI were installed in it by this step. This environment supersedes the earlier disposable Python venv as the proposed tool environment for future audit work; the earlier external venv remains untouched. The revised Mermaid tool proposal is `G1_mermaid_render_conda_addendum.md` and still requires explicit G1 approval.

## 2026-11-16 Mermaid approval and install

The owner then approved the exact `render_e8_mermaid_conda.ps1` G1 addendum. npm installed `@mermaid-js/mermaid-cli@12.2.0` under `<project-conda-env>\mermaid-cli-12.2.0`, with JavaScript dependencies managed by npm and the system Node runtime. Install exit `0`, 192 packages added; the log contains a non-fatal npm update notice. Render outputs and cache stayed under the external audit runtime folder. The first 15-block render had two parse failures; the targeted rerender passed. See `../evidence/E8_mermaid_render_attempt.md` and `../evidence/E8_D06_rerender_result.md`. Product dependencies were not installed in the Conda environment by this tool action.

## 2026-11-16 owner-authorized visual pilot addendum

The owner cloned `vendor/diagram-design` and `vendor/pele` after the frozen audit
baseline, then directed the D-04 presentation pilot. The clones were read-only to
this audit. Diagram Design's existing Python extractor ran from its vendor path;
Pele was built in an external temporary source copy, with a partial npm build
failure and a successful direct render from the emitted bundle. The exact commands,
exits, external runtime paths, and D-04 comparison are in
`D04_visual_pilot_result.md`. No vendor tool became a product dependency or
replaced a canonical audit diagram. The two new vendor directories account for
the outside-audit status increase from 45 to 47; `check_e10_scope.py` verifies
the frozen 45 paths separately.
