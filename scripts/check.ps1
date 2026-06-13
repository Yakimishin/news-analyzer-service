param(
    [switch]$SkipPytest,
    [switch]$SkipDockerConfig
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$ToolingDir = Join-Path $Root ".tooling"
$TmpDir = Join-Path $ToolingDir "tmp"
New-Item -ItemType Directory -Force $TmpDir | Out-Null

$env:POETRY_PYTHON_INSTALLATION_DIR = Join-Path $ToolingDir "python"
$env:POETRY_DATA_DIR = Join-Path $ToolingDir "poetry-data"
$env:POETRY_VIRTUALENVS_IN_PROJECT = "true"
$env:POETRY_CACHE_DIR = Join-Path $ToolingDir "poetry"
$env:PYTHONPYCACHEPREFIX = Join-Path $ToolingDir "cache/python"
$env:RUFF_CACHE_DIR = Join-Path $ToolingDir "cache/ruff"
$env:TEMP = $TmpDir
$env:TMP = $TmpDir

$LocalPoetry = Join-Path $ToolingDir "poetry-runtime/Scripts/poetry.exe"
$Poetry = if (Test-Path $LocalPoetry) { $LocalPoetry } else { "poetry" }

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath $($Arguments -join ' ') завершился с кодом $LASTEXITCODE."
    }
}

Push-Location $Root
try {
    if (-not $SkipPytest) {
        Invoke-CheckedCommand -FilePath $Poetry -Arguments @("run", "pytest")
    }

    Invoke-CheckedCommand -FilePath $Poetry -Arguments @("run", "ruff", "check", ".")
    Invoke-CheckedCommand -FilePath $Poetry -Arguments @("run", "ruff", "format", "--check", ".")

    if (-not $SkipDockerConfig) {
        Invoke-CheckedCommand -FilePath "docker" -Arguments @("compose", "config", "--quiet")
    }

    Write-Host "Все проверки прошли успешно."
}
finally {
    Pop-Location
}
