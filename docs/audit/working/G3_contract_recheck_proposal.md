# G3 addendum: command-scoped Git trust recheck

Status: **approved and executed** under the audit plan's hard G3 runtime-command gate. The owner explicitly approved the contract recheck after reviewing this exact proposal. The frozen script ran once; its entry and contract exits were both `0`. See `../evidence/G3_contract_recheck_result.md`.

Working directory: `<repo-root>`. Exact entry command:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\run_g3_contract_recheck.ps1
```

Script SHA-256: `734301a0a9e76267ac7936821e743b5faddfabd5832e01288bc1149d2df6a824`. The file parses with zero PowerShell syntax errors. Any edit voids the proposed approval.

The script uses the existing approved isolated Python at `<external-temp>\CC_Loto_Audit_20261115\venv\Scripts\python.exe` and invokes the exact native command `run_tests.py --layer contract --pattern 'test*.py' --verbosity 1`. It sets `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=safe.directory`, and `GIT_CONFIG_VALUE_0=<repo-root>` for that process and its Git subprocesses only. It does not change global, system, local, or worktree Git configuration. Input/output/cache/temp environment paths remain isolated outside the repository. The full log is `<external-temp>\CC_Loto_Audit_20261115\runtime\contract_git_safe_recheck.log`, distinct from prior logs. The wrapper exits with the integer test exit code.

Purpose: determine whether the sole contract-layer failure was Git's owner mismatch. This recheck does not address the aggregate's source-level `sys.path` failure or Windows webapp log-handle error. Those remain failures. Before running, recheck the 45 preserved baseline paths and script hash; afterward compare the same paths and record counts, skips, warnings, exit code, and log path. No package install, product fix, or global trust change is included.
