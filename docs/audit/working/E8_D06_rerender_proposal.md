# E8 D-06 targeted rerender — frozen correction

Status: **ready under the owner's existing G1 Mermaid tool approval**. The first approved render installed Mermaid CLI successfully and rendered 13 of 15 blocks; only D-06 W03/W04 failed because `Opt` is parsed as a sequence keyword (`../evidence/E8_mermaid_render_attempt.md`). No new tool, package install, product command, or diagram scope is added. The previously approved proposal called for a renewed frozen review when input changed; this record supplies it.

Working directory `<repo-root>`. Exact command:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\rerender_e8_d06.ps1
```

Script SHA-256: `fec4dcc1920b36c7c95fc58458443ebec412c8e95f35fdce47f9a67499a12c40`; PowerShell parse errors: 0. Unchanged extractor `extract_e8_mermaid.py` SHA-256: `685bda5c22cca0c0122988929a67cb19867bf5e67a7ff28299ff75220fdebaa1`. Refreshed ten-diagram manifest `evidence/diagram_source_hashes.csv` SHA-256: `b924366dcd4c993ffdc24b9de9f926f0e2a92190c1a72541dea7b583fa7ab188`. D-06 v3 SHA-256: `915f01f1da047c0bfe571f475961018a905128dad758c89f3ab3c56aa98ce12c`; other nine diagram file hashes are unchanged from the first proposal.

The script verifies existing `<project-conda-env>\mermaid-cli-12.2.0\node_modules\.bin\mmdc.cmd` and Conda Python, re-extracts all 15 blocks after the manifest hash check, and invokes `mmdc.cmd` only for `D-06-03.mmd` and `D-06-04.mmd`. Inputs, two SVGs, two full logs, and `rerender_exits.csv` stay under the external `<external-temp>\CC_Loto_Audit_20261115\runtime\diagram_render` folder. The five other D-06 blocks were byte-identical to their previously successful inputs; all other diagram files remained frozen. No install, deletion, or repository write occurs in this script.

Before running, recheck script/extractor/manifest hashes, current Git, and the 45 preserved outside-audit paths. After running, inspect integer exits and SVG XML, rerun static content checks, and update the register literally. A nonzero exit remains a failed render until repaired and rerun.
