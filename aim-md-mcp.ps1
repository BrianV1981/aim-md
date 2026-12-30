#!/usr/bin/env pwsh
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $MyInvocation.MyCommand.Definition
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$Candidates = @(
    (Join-Path $ROOT ".venv\Scripts\python.exe"),
    (Join-Path $ROOT "backend\.venv\Scripts\python.exe"),
    (Join-Path $ROOT "joshua_os\venv\Scripts\python.exe"),
    (Join-Path $ROOT "..\..\joshua_os\venv\Scripts\python.exe")
)

$PY = $null
foreach ($cand in $Candidates) {
    if (Test-Path -LiteralPath $cand) {
        $PY = (Resolve-Path -LiteralPath $cand).Path
        break
    }
}
if (-not $PY) {
    $PY = "python"
}

$BACKEND = Join-Path $ROOT "backend"
$env:PYTHONPATH = if ($env:PYTHONPATH) { "$BACKEND;$env:PYTHONPATH" } else { $BACKEND }
& $PY -m aim_md.mcp_server @args
exit $LASTEXITCODE
