param(
    [Parameter(Mandatory = $true)]
    [string]$TesseraePath,

    [int]$Port = 8765,

    [string]$PythonPath
)

$ErrorActionPreference = "Stop"

$checkout = (Resolve-Path -LiteralPath $TesseraePath).Path
$pluginSource = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..\ha_heat_pump")).Path
$dataRoot = (Join-Path $PSScriptRoot "..\data")
$dataRoot = [System.IO.Path]::GetFullPath($dataRoot)
$marketplacePath = Join-Path $dataRoot "marketplace"
$pluginTarget = Join-Path $marketplacePath "ha_heat_pump"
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
$pluginLinkExists = Test-Path -LiteralPath $pluginTarget
if ($pluginLinkExists) {
    $existingPluginPath = Get-Item -Force -LiteralPath $pluginTarget
    if (-not ($existingPluginPath.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) {
        throw "A ha_heat_pump path already exists in the persistent marketplace directory and is not a junction: $pluginTarget. Refusing to overwrite it."
    }
    $existingTarget = (Resolve-Path -LiteralPath $existingPluginPath.Target).Path
    if ($existingTarget -ine $pluginSource) {
        throw "The existing ha_heat_pump junction points to a different source: $existingTarget. Refusing to overwrite it."
    }
}
if ($PythonPath) {
    if (Test-Path -LiteralPath $PythonPath) {
        $pythonCommand = (Resolve-Path -LiteralPath $PythonPath).Path
    }
    else {
        $resolvedCommand = Get-Command $PythonPath -ErrorAction SilentlyContinue
        if (-not $resolvedCommand) {
            throw "Python executable not found: $PythonPath"
        }
        $pythonCommand = $resolvedCommand.Source
    }
    $pythonArgs = @()
}
elseif (Test-Path -LiteralPath (Join-Path $checkout ".venv\Scripts\python.exe")) {
    $pythonCommand = Join-Path $checkout ".venv\Scripts\python.exe"
    $pythonArgs = @()
}
elseif (Get-Command uv -ErrorAction SilentlyContinue) {
    $pythonCommand = (Get-Command uv).Source
    $pythonArgs = @("run", "python")
}
else {
    $systemPython = Get-Command python -ErrorAction SilentlyContinue
    if ($systemPython) {
        $pythonCommand = $systemPython.Source
        $pythonArgs = @()
    }
    else {
        $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
        if (-not $pythonLauncher) {
            throw "No checkout .venv, uv, or system Python was found. Install Python or pass -PythonPath."
        }
        $pythonCommand = $pythonLauncher.Source
        $pythonArgs = @("-3")
    }
}

$env:TESSERAE_DATA_ROOT = $dataRoot
$env:TESSERAE_BIND_HOST = "127.0.0.1"
$env:TESSERAE_BIND_PORT = [string]$Port

Push-Location $checkout
try {
    $null = & $pythonCommand @pythonArgs -c "import app.main" 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "The selected Python cannot import Tesserae and its dependencies. Install the Tesserae requirements in that environment or rerun with -PythonPath pointing to a configured interpreter."
    }

    New-Item -ItemType Directory -Path $marketplacePath -Force | Out-Null
    if (-not $pluginLinkExists) {
        New-Item -ItemType Junction -Path $pluginTarget -Target $pluginSource | Out-Null
    }

    & $pythonCommand @pythonArgs -m app.main --dev --host 127.0.0.1 --port $Port
}
finally {
    Pop-Location
}
