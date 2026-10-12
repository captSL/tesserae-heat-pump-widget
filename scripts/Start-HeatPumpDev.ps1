param(
    [Parameter(Mandatory = $true)]
    [string]$TesseraePath,

    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"

$checkout = (Resolve-Path -LiteralPath $TesseraePath).Path
$pluginSource = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..\ha_heat_pump")).Path
$pluginTarget = Join-Path $checkout "plugins\ha_heat_pump"
$dataRoot = (Join-Path $PSScriptRoot "..\data")
$dataRoot = [System.IO.Path]::GetFullPath($dataRoot)
$envFile = Join-Path (Join-Path $PSScriptRoot "..") ".env"

if (-not (Test-Path -LiteralPath $envFile)) {
    & (Join-Path $PSScriptRoot "Initialize-LocalDev.ps1")
}
$secretLine = Get-Content -LiteralPath $envFile |
    Where-Object { $_ -like "TESSERAE_SECRET_KEY=*" } |
    Select-Object -First 1
if (-not $secretLine -or $secretLine -notmatch '^TESSERAE_SECRET_KEY=(?<key>[0-9a-fA-F]{64})$') {
    throw "Local .env must contain a 64-character hexadecimal TESSERAE_SECRET_KEY. Rerun scripts\Initialize-LocalDev.ps1 after safely removing the invalid .env."
}
$env:TESSERAE_SECRET_KEY = $Matches["key"]

if (-not (Test-Path -LiteralPath (Join-Path $checkout "app\main.py"))) {
    throw "TesseraePath must point to a Tesserae source checkout containing app\main.py."
}
if (-not (Test-Path -LiteralPath (Join-Path $checkout "plugins"))) {
    throw "The selected Tesserae checkout does not contain a plugins directory."
}
if (Test-Path -LiteralPath $pluginTarget) {
    throw "A ha_heat_pump path already exists in the Tesserae checkout: $pluginTarget. Remove or rename it before linking this plugin."
}
if (-not (Test-Path -LiteralPath (Join-Path $checkout ".venv\Scripts\python.exe")) -and
    -not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "No checkout .venv Python or uv was found. Install the Tesserae development dependencies, then rerun this script."
}

New-Item -ItemType Directory -Path $dataRoot -Force | Out-Null
New-Item -ItemType Junction -Path $pluginTarget -Target $pluginSource | Out-Null

$env:TESSERAE_DATA_ROOT = $dataRoot
$env:TESSERAE_BIND_HOST = "127.0.0.1"
$env:TESSERAE_BIND_PORT = [string]$Port

Push-Location $checkout
try {
    if (Test-Path -LiteralPath (Join-Path $checkout ".venv\Scripts\python.exe")) {
        & (Join-Path $checkout ".venv\Scripts\python.exe") -m app.main --dev --host 127.0.0.1 --port $Port
    }
    elseif (Get-Command uv -ErrorAction SilentlyContinue) {
        & uv run python -m app.main --dev --host 127.0.0.1 --port $Port
    }
}
finally {
    Pop-Location
}
