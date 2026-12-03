# G1 tool addendum: Mermaid CLI in owner-selected Conda environment

Status: **owner approved and executed**. The owner selected and authorized creation of `<project-conda-env>`; Conda created it with Python 3.13.18 and pip 26.2.2. The owner then explicitly approved this G1 Mermaid renderer command. Its first execution installed the tool and rendered 13/15 blocks, with two D-06 parse failures; those two were corrected and successfully rerendered under the existing tool authorization. Literal results are in `../evidence/E8_mermaid_render_attempt.md` and `../evidence/E8_D06_rerender_result.md`. The prior temp-folder renderer proposal was superseded and never executed.

Purpose: render the 15 Mermaid blocks in the nine audit-local content-review files D-01 and D-03 through D-10. D-02 is a validated plain text tree. The official [Mermaid CLI npm package](https://www.npmjs.com/package/%40mermaid-js/mermaid-cli) listed version `12.2.0` on 2026-11-16 and documents local installation and SVG output.

Working directory `<repo-root>`. Exact entry command:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\render_e8_mermaid_conda.ps1
```

Frozen script SHA-256: `8cd3902226548ebf94dcd5cfc4e9afea23960bc1174630da16707e7ab7024bf3`; PowerShell parse: zero errors. Frozen extractor `docs/audit/working/extract_e8_mermaid.py` SHA-256: `685bda5c22cca0c0122988929a67cb19867bf5e67a7ff28299ff75220fdebaa1`. The ten diagram versions are frozen in `docs/audit/evidence/diagram_source_hashes.csv`, SHA-256 `c52ef9b5c3cae2eb7d9e9996a1673acac8b8fd0b6b6966d09342dd9182b10f46`; extraction stops if any differs. Edits require renewed hash review.

The script uses the existing system Node/npm (`node v25.9.0`, `npm 11.12.1`) to install exactly `@mermaid-js/mermaid-cli@12.2.0` with npm `--prefix` under **`<project-conda-env>\mermaid-cli-12.2.0`**, from `https://registry.npmjs.org/`. Thus the renderer package lives inside the owner-selected Conda environment directory; npm manages its JavaScript dependencies. Node itself is currently system-installed, not a Conda package. npm cache and Puppeteer browser cache stay in the external audit runtime folder. The CLI and its browser dependency may be downloaded. No global npm installation, product dependency edit, or repository `node_modules` is included.

After install, the script uses **`<project-conda-env>\python.exe`** to extract the frozen blocks to `<external-temp>\CC_Loto_Audit_20261115\runtime\diagram_render`, then runs the installed `mmdc.cmd` on each to produce 15 SVGs there. Full install/render logs and integer exits remain under that external runtime folder. The script fails if install/extraction fails, any block fails, or the block count differs from 15. It does not delete files or change product source, controlled data, plans, dependencies, indexes, or Git configuration.

Before execution: verify the three frozen hashes and current Git/baseline integrity. After execution: inspect all 15 exits and SVGs, record warnings and failures, rerun content checks, compare the 45 preserved outside-audit paths, and update the diagram register literally. Successful rendering is required before changing any Mermaid status to Validated.
