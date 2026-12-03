# E8 Mermaid render attempt — 2026-11-16

**Later correction:** D-06 W03/W04 were renamed and rerendered successfully; see [E8 D-06 rerender result](E8_D06_rerender_result.md). The initial two failures below remain their literal historical results.

The owner explicitly approved the frozen `working/G1_mermaid_render_conda_addendum.md` command. Preflight matched the SHA-256 values of `render_e8_mermaid_conda.ps1` (`8cd3902226548ebf94dcd5cfc4e9afea23960bc1174630da16707e7ab7024bf3`), `extract_e8_mermaid.py` (`685bda5c22cca0c0122988929a67cb19867bf5e67a7ff28299ff75220fdebaa1`), and `evidence/diagram_source_hashes.csv` (`c52ef9b5c3cae2eb7d9e9996a1673acac8b8fd0b6b6966d09342dd9182b10f46`). Ten diagram file hashes matched the manifest. `python docs/audit/working/verify_baseline.py` exited 0 with 45/45 outside-audit paths and zero mismatches. HEAD and origin/main were both `bda0db3cf913207c254064b0681f7f309a536ec6`, divergence `0 0`.

Exact entry command, working directory `<repo-root>`:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\render_e8_mermaid_conda.ps1
```

The entry exited **1** because two renders failed. npm install exited **0**, adding 192 packages under `<project-conda-env>\mermaid-cli-12.2.0`; install log `<external-temp>\CC_Loto_Audit_20261115\runtime\mermaid_install.log` contains a non-fatal npm minor-version notice. The extractor exited **0**, writing 15 `.mmd` blocks to `...\runtime\diagram_render\`. Full per-block logs, SVGs, manifest, and `render_exits.csv` are in that external folder.

**13/15** blocks rendered with integer exit **0**: D-01, D-03, D-04, D-05, D-06 blocks 1/2/5/6/7, D-07, D-08, D-09, and D-10. Their 13 SVGs exist, are nonempty, and parse as XML. This is syntax/render evidence, not a visual layout inspection. **2/15** blocks failed with integer exit **1**: D-06 blocks 3 and 4. Logs `D-06-03.log` and `D-06-04.log` identify a Mermaid sequence parse error at arrows to participant `Opt`: the parser treats `opt` as a reserved token.

The audit-local `diagrams/D-06.md` was corrected to use participant ID `Orch` in W03/W04. Its other five block texts were compared byte-for-byte with the prior rendered `.mmd` inputs and remained unchanged. `evidence/diagram_source_hashes.csv` was refreshed for D-06 only. The corrected two blocks are **not yet rendered**, and the earlier render remains a failed check; a frozen two-block recheck proposal is in `working/E8_D06_rerender_proposal.md`.

After the initial render, `python docs/audit/working/verify_baseline.py` exited **0**: 45 outside-audit paths, zero mismatches. The tool install and render artifacts were outside the repository; only audit documentation/diagram corrections were written under `docs/audit/`.
