# G3-gated exact runtime command script. Do not execute before owner approval.
$ErrorActionPreference = 'Stop'
$auditRoot = '<external-temp>\CC_Loto_Audit_20261115\runtime'
$venv = '<external-temp>\CC_Loto_Audit_20261115\venv'
$py = Join-Path $venv 'Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $auditRoot,(Join-Path $auditRoot 'temp'),(Join-Path $auditRoot 'mpl'),(Join-Path $auditRoot 'cache') | Out-Null
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = '<repo-root>\src;<repo-root>'
$env:DYNAMIX_OUTPUT_DIR = Join-Path $auditRoot 'output'
$env:DYNAMIX_MODEL_CACHE_DIR = Join-Path $auditRoot 'model_cache'
$env:DYNAMIX_DATA_FILE = Join-Path $auditRoot 'baseline_input.csv'
$env:TEMP = Join-Path $auditRoot 'temp'
$env:TMP = Join-Path $auditRoot 'temp'
$env:MPLCONFIGDIR = Join-Path $auditRoot 'mpl'
$env:XDG_CACHE_HOME = Join-Path $auditRoot 'cache'
$env:PIP_NO_CACHE_DIR = '1'
$env:PIP_DISABLE_PIP_VERSION_CHECK = '1'
$env:CC_LOTO_AUDIT_RUNTIME_DIR = $auditRoot
$results = Join-Path $auditRoot 'command_exits.csv'
'command,exit_code' | Set-Content -LiteralPath $results -Encoding utf8

function Invoke-AuditCommand([string]$name,[string]$executable,[string[]]$arguments,[bool]$stopOnFailure = $false) {
    $log = Join-Path $auditRoot "$name.log"
    & $executable @arguments *> $log
    $exit = $LASTEXITCODE
    "$name,$exit" | Add-Content -LiteralPath $results -Encoding utf8
    Write-Output "$name exit=$exit log=$log"
    if ($stopOnFailure -and $exit -ne 0) { throw "$name failed with exit $exit; stop before dependent command" }
}

Invoke-AuditCommand 'venv_create' '<user-python-root>\Python313\python.exe' @('-m','venv',$venv) $true
Invoke-AuditCommand 'requirements_install' $py @('-m','pip','install','-r','requirements.lock') $true
Invoke-AuditCommand 'support_deps_install' $py @('-m','pip','install','PyYAML','jsonschema') $true
Invoke-AuditCommand 'synthetic_input' $py @('docs\audit\working\make_synthetic_input.py') $true
Invoke-AuditCommand 'cli_help' $py @('-m','dynamix.entrypoints.run_cli','--help')
Invoke-AuditCommand 'stat_help' $py @('-m','dynamix.stat','--help')
Invoke-AuditCommand 'opt_help' $py @('-m','dynamix.entrypoints.orchestrator','--help')
Invoke-AuditCommand 'report_help' $py @('-m','dynamix.entrypoints.stat_report','--help')
Invoke-AuditCommand 'core_unit' $py @('run_tests.py','--layer','core-unit','--pattern','test*.py','--verbosity','1')
Invoke-AuditCommand 'contract' $py @('run_tests.py','--layer','contract','--pattern','test*.py','--verbosity','1')
Invoke-AuditCommand 'state_integrity' $py @('run_tests.py','--layer','state-integrity','--pattern','test*.py','--verbosity','1')
Invoke-AuditCommand 'aggregate' $py @('run_tests.py','--pattern','test*.py','--verbosity','1')
Invoke-AuditCommand 'synthetic_cases' $py @('docs\audit\working\synthetic_runtime.py')
