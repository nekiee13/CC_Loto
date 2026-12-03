# G3 contract recheck result — 2026-11-15

Owner explicitly approved the exact `working/G3_contract_recheck_proposal.md` command. Before execution, SHA-256 of `working/run_g3_contract_recheck.ps1` matched the frozen `734301a0a9e76267ac7936821e743b5faddfabd5832e01288bc1149d2df6a824`; PowerShell syntax had previously parsed with zero errors. `python docs/audit/working/verify_baseline.py` exited `0`: 45 frozen outside-audit paths, 45 live outside-audit paths, zero mismatches. HEAD and `origin/main` were both `bda0db3cf913207c254064b0681f7f309a536ec6`, with divergence `0 0`.

Working directory: `<repo-root>`. Exact entry command:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\run_g3_contract_recheck.ps1
```

Entry exit **0**. The script invoked the existing isolated `<external-temp>\CC_Loto_Audit_20261115\venv\Scripts\python.exe` with exact native arguments `run_tests.py --layer contract --pattern 'test*.py' --verbosity 1`. It set process-scoped Git configuration environment variables `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=safe.directory`, `GIT_CONFIG_VALUE_0=<repo-root>` for the test's Git subprocess. It did not edit Git config files. Full log: `<external-temp>\CC_Loto_Audit_20261115\runtime\contract_git_safe_recheck.log`.

The native contract command exited **0**. Log summary: `Ran 31 tests in 0.692s`, `OK`, no failures/errors/skips reported. It also printed `PyTorch is not installed. DynaMix forecasting is disabled.` and `probe: passed (injected)`; these are preserved in the full log and do not establish optional model behavior. This result supports the explanation that Git's repository-ownership refusal caused the earlier contract failure. It does **not** erase that earlier run's failure or rerun the default aggregate.

Post-run `python docs/audit/working/verify_baseline.py` exited **0**: 45 outside-audit paths matched, zero mismatches. `git rev-list --left-right --count HEAD...origin/main` returned `0 0`. The default aggregate from G3 v2 remains **failed**: 191 tests, two failures, one error, six skips (`E7_runtime_results.md`). Its source-level `sys.path.insert` failure and Windows webapp log-handle error were not addressed by this recheck.
