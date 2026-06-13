param(
    [Parameter(Mandatory = $true)]
    [string]$AnalysisId,

    [switch]$OpenBrowser,

    [string]$OutputPath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$ResultUrl = "http://127.0.0.1:8000/analysis-runs/$AnalysisId/result"

if ($OpenBrowser) {
    Start-Process $ResultUrl
    Write-Host "Открыт URL: $ResultUrl"
    exit 0
}

$Result = Invoke-RestMethod -Uri $ResultUrl -Method Get
$Json = $Result | ConvertTo-Json -Depth 50

if ($OutputPath) {
    $FullOutputPath = if ([System.IO.Path]::IsPathRooted($OutputPath)) {
        $OutputPath
    }
    else {
        Join-Path $Root $OutputPath
    }

    $OutputDirectory = Split-Path $FullOutputPath -Parent
    if ($OutputDirectory) {
        New-Item -ItemType Directory -Force $OutputDirectory | Out-Null
    }

    Set-Content -Path $FullOutputPath -Value $Json -Encoding UTF8
    Write-Host "JSON сохранен: $FullOutputPath"
}
else {
    $Json
}
