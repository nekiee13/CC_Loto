# E8 D-06 corrected render result — 2026-11-16

The owner's G1 approval installed and authorized use of Mermaid CLI 12.2.0 under `<project-conda-env>`. The first render's only failures were D-06 blocks 3 and 4 (`E8_mermaid_render_attempt.md`). The current W03/W04 diagram IDs use `Orch` instead of Mermaid's reserved `opt` token. The five other D-06 blocks were byte-identical as text to their previously successful render inputs.

Before the targeted rerun, hashes matched the frozen `working/E8_D06_rerender_proposal.md`: `rerender_e8_d06.ps1` SHA-256 `fec4dcc1920b36c7c95fc58458443ebec412c8e95f35fdce47f9a67499a12c40`, unchanged extractor SHA-256 `685bda5c22cca0c0122988929a67cb19867bf5e67a7ff28299ff75220fdebaa1`, and updated diagram source manifest SHA-256 `b924366dcd4c993ffdc24b9de9f926f0e2a92190c1a72541dea7b583fa7ab188`. All ten diagram hashes matched; 45/45 preserved outside-audit paths matched with zero differences; Git divergence remained `0 0`.

Working directory `<repo-root>`. Exact command:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\rerender_e8_d06.ps1
```

Entry exit **0**. Extraction exit **0**, finding 15 blocks. `D-06-03` exit **0** and `D-06-04` exit **0**; their logs contain only `Generating single mermaid chart`. The full logs, `rerender_exits.csv`, SVGs, and extracted input manifest are under `<external-temp>\CC_Loto_Audit_20261115\runtime\diagram_render`. No npm install was repeated.

`python docs/audit/working/check_render_outputs.py` exited **0** after its newline-normalization comparison was corrected: 15 manifest blocks, 13 original successes, 2 targeted rerender successes, **15 nonempty parseable SVGs**, zero errors. The first checker attempt exited 1 because it compared raw Windows CRLF file hashes to LF-normalized source text; that was a checker defect, not a diagram change. The corrected checker still verifies each extracted input's original SHA-256 and exact normalized Mermaid text in the current final diagram file. A final ten-file hash list after updating prose-only validation notes is in `diagram_final_hashes.csv`; no Mermaid block changed after its successful render.

The static arrow, node, graph-export, and required-set checks also exited **0** after correction: D-04 13/13 arrows; D-05 10/10; D-03/D-07/D-09 38/38 mapped nodes; DOT 110/110 nodes and 217/217 import sites; 10 diagram pairs and 15 Mermaid blocks with zero structural problems. Final `python docs/audit/working/verify_baseline.py` exit **0**: 45/45 outside-audit paths, zero mismatches. Graphical layout was not inspected in a viewer; SVG generation and XML parsing establish rendering, while content checks establish only their scoped static facts.
