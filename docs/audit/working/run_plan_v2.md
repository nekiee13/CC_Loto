# Revised G3 command proposal (v2) — 2026-11-15

**Owner approved v2 on 2026-11-15 by replying “proceed” to the exact v2 approval request.** The owner had previously approved `run_g3.ps1` at SHA-256 `e39158985261956dbd8cd7636214afacb535c6102ca0686cfd7693f4e5beb1d8`, which was attempted four times and stopped at pip's warning from the machine-configured extra index. The exact [attempt evidence](../evidence/G3_runtime_attempts.md) records script exit `1` each time and all downstream checks as not-run.

## Exact entry command to approve

Working directory `<repo-root>`, shell Windows PowerShell:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File docs\audit\working\run_g3_v2.ps1
```

Script SHA-256: `81211fd274339dab2a50a881bd51a06268c39d1e163fccce15203ca15c71dccb`. Its two unchanged helpers are `make_synthetic_input.py` SHA-256 `68622f3c9517bced1cf459a261e8c5ff0c94c3285ebae45437b5e097faa3c129` and `synthetic_runtime.py` SHA-256 `596bab5b7a6f6512ceff4539dcf1f0c98875994a25997b5d3ce15e6eb5a4a656`. Any file edit requires a fresh review and hash.

## Changes from the approved v1

1. Set `PIP_INDEX_URL` and `PIP_EXTRA_INDEX_URL` to `https://pypi.org/simple` within the script. The machine pip configuration's extra host `pypi.ngc.nvidia.com` returns NXDOMAIN, while `pypi.org` resolves and TCP port 443 worked in the escalated connectivity probe. The same primary host is used for both pip index variables to override the broken extra host.
2. Set `$ErrorActionPreference='Continue'` only around each native command invocation, restore the prior preference immediately afterward, and record `$LASTEXITCODE`. A pip warning will then remain in the full per-command log; a nonzero installer exit still stops dependent commands. This fixes v1's missing integer pip exit when PowerShell treated a warning as a terminating `NativeCommandError`.

No other operation or product scope changes. The venv remains `<external-temp>\CC_Loto_Audit_20261115\venv`; disposable input, output, caches, logs, and `command_exits.csv` remain under `<external-temp>\CC_Loto_Audit_20261115\runtime`, outside the repository. The script uses only invented data, no `DATA.csv` rows or golden fixture content in audit output. Network access is required for pinned dependency download and may need a sandbox escalation even with this approval.

## Exact operation list in v2

| Order | Operation, arguments in `run_g3_v2.ps1` | Output/check |
|---:|---|---|
| 1 | Python 3.13.13 `-m venv <venv>` | isolated venv; stop on nonzero exit |
| 2 | `<venv>\Scripts\python.exe -m pip install -r requirements.lock` | pinned core dependencies; stop on nonzero exit |
| 3 | `<venv>\Scripts\python.exe -m pip install PyYAML jsonschema` | support test dependencies; stop on nonzero exit |
| 4 | `<venv>\Scripts\python.exe docs\audit\working\make_synthetic_input.py` | invented 240-row CSV; stop on nonzero exit |
| 5–8 | `<venv>\Scripts\python.exe -m dynamix.entrypoints.run_cli --help`, `-m dynamix.stat --help`, `-m dynamix.entrypoints.orchestrator --help`, `-m dynamix.entrypoints.stat_report --help` | CLI smoke logs |
| 9–11 | `<venv>\Scripts\python.exe run_tests.py --layer core-unit`, `--layer contract`, `--layer state-integrity`, each with `--pattern test*.py --verbosity 1` | focused native unittest layers |
| 12 | `<venv>\Scripts\python.exe run_tests.py --pattern test*.py --verbosity 1` | default aggregate, six layers; optional excluded |
| 13 | `<venv>\Scripts\python.exe docs\audit\working\synthetic_runtime.py` | nine narrow synthetic transformation cases |

`<venv>` is the exact temp path stated above; the full literal commands and log wrapper are in the frozen script. Every operation remains classed `Needs approval` under T0.4. No GUI, optional heavy model, real-data forecast, maintenance installer, or StatGrid merge is added. Full stdout/stderr and integer exit codes are intended in the external runtime folder; missing or failed checks must be labeled literally. Recheck the 45 baseline paths and frozen hashes before execution, and compare them after.
