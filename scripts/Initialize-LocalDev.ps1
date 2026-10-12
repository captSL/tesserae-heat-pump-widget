$ErrorActionPreference = "Stop"

$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$envPath = Join-Path $repoRoot ".env"

if (Test-Path -LiteralPath $envPath) {
    Write-Output "Local .env already exists; it was left unchanged."
    return
}

$bytes = New-Object byte[] 32
$generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $generator.GetBytes($bytes)
}
finally {
    $generator.Dispose()
}
$secret = [System.BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
$line = "TESSERAE_SECRET_KEY=$secret"
[System.IO.File]::WriteAllText($envPath, $line + [Environment]::NewLine, [System.Text.Encoding]::ASCII)
$secret = $null
$bytes = $null

Write-Output "Created the ignored local .env with a persistent Tesserae secret key."
