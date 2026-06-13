param(
    [switch]$Volumes
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $Root
try {
    $DockerArgs = @("compose", "down")
    if ($Volumes) {
        $DockerArgs += "-v"
    }

    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "docker $($DockerArgs -join ' ') завершился с кодом $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
