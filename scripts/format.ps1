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

Push-Location $Root
try {
    & $Poetry run ruff format .
    if ($LASTEXITCODE -ne 0) {
        throw "$Poetry run ruff format . завершился с кодом $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
