param(
    [switch]$NoBuild,
    [int]$HealthTimeoutSeconds = 90
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$EnvPath = Join-Path $Root ".env"

if (-not (Test-Path $EnvPath)) {
    throw ".env не найден. Сначала создай его через .\scripts\setup-env.ps1 и добавь OPENROUTER_API_KEY."
}

Push-Location $Root
try {
    $DockerArgs = @("compose", "up", "-d")
    if (-not $NoBuild) {
        $DockerArgs = @("compose", "up", "--build", "-d")
    }

    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "docker $($DockerArgs -join ' ') завершился с кодом $LASTEXITCODE."
    }

    & (Join-Path $PSScriptRoot "health.ps1") -Wait -TimeoutSeconds $HealthTimeoutSeconds

    Write-Host "Сервисы запущены."
    Write-Host "API: http://127.0.0.1:8000"
}
finally {
    Pop-Location
}
