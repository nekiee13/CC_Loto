# Exact G3 addendum: do not execute without owner approval of this file and hash.
$ErrorActionPreference = 'Stop'
$runtimeRoot = '<external-temp>\CC_Loto_Audit_20261115\runtime'
$python = '<external-temp>\CC_Loto_Audit_20261115\venv\Scripts\python.exe'
$log = Join-Path $runtimeRoot 'contract_git_safe_recheck.log'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Approved isolated Python is unavailable' }
if (-not (Test-Path -LiteralPath $runtimeRoot -PathType Container)) { throw 'Approved runtime root is unavailable' }
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = '<repo-root>\src;<repo-root>'
$env:DYNAMIX_DATA_FILE = Join-Path $runtimeRoot 'baseline_input.csv'
$env:DYNAMIX_OUTPUT_DIR = Join-Path $runtimeRoot 'output'
$env:DYNAMIX_MODEL_CACHE_DIR = Join-Path $runtimeRoot 'model_cache'
$env:TEMP = Join-Path $runtimeRoot 'temp'
$env:TMP = Join-Path $runtimeRoot 'temp'
$env:GIT_CONFIG_COUNT = '1'
$env:GIT_CONFIG_KEY_0 = 'safe.directory'
$env:GIT_CONFIG_VALUE_0 = '<repo-root>'
$priorPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    & $python run_tests.py --layer contract --pattern 'test*.py' --verbosity 1 *> $log
    $code = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $priorPreference
}
Write-Output "contract_git_safe_recheck exit=$code log=$log"
exit $code
