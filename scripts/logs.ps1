param(
    [ValidateSet("all", "api", "worker", "postgres", "redis")]
    [string]$Service = "all",

    [switch]$Follow,

    [int]$Tail = 200
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Push-Location $Root
try {
    $DockerArgs = @("compose", "logs", "--tail", "$Tail")
    if ($Follow) {
        $DockerArgs += "-f"
    }
    if ($Service -ne "all") {
        $DockerArgs += $Service
    }

    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "docker $($DockerArgs -join ' ') завершился с кодом $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
