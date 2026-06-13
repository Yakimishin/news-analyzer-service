Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $Root
try {
    docker compose config --quiet
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose config --quiet завершился с кодом $LASTEXITCODE."
    }
    Write-Host "Docker Compose конфигурация валидна."
}
finally {
    Pop-Location
}
