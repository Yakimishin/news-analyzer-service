param(
    [string]$SamplePath = "data/sample_news.json",
    [int]$PollIntervalSeconds = 5,
    [int]$TimeoutSeconds = 300,
    [switch]$OpenBrowser
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$SampleFullPath = Join-Path $Root $SamplePath

if (-not (Test-Path $SampleFullPath)) {
    throw "Файл с новостями не найден: $SampleFullPath"
}

Push-Location $Root
try {
    & (Join-Path $PSScriptRoot "health.ps1") -Wait -TimeoutSeconds 60 | Out-Null

    $Body = Get-Content -Raw $SampleFullPath
    $CreateResponse = Invoke-RestMethod `
        -Uri "http://127.0.0.1:8000/analysis-runs" `
        -Method Post `
        -ContentType "application/json" `
        -Body $Body

    $AnalysisId = $CreateResponse.analysis_id
    Write-Host "analysis_id: $AnalysisId"

    $Deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        $StatusResponse = Invoke-RestMethod `
            -Uri "http://127.0.0.1:8000/analysis-runs/$AnalysisId" `
            -Method Get

        Write-Host ("status: {0}, processed: {1}, failed: {2}" -f `
            $StatusResponse.status, `
            $StatusResponse.processed_news, `
            $StatusResponse.failed_news)

        if ($StatusResponse.status -in @("completed", "partial_completed", "failed")) {
            break
        }

        Start-Sleep -Seconds $PollIntervalSeconds
    } while ((Get-Date) -lt $Deadline)

    if ($StatusResponse.status -notin @("completed", "partial_completed", "failed")) {
        throw "Анализ не завершился за $TimeoutSeconds секунд. analysis_id: $AnalysisId"
    }

    $ResultUrl = "http://127.0.0.1:8000/analysis-runs/$AnalysisId/result"
    $Result = Invoke-RestMethod -Uri $ResultUrl -Method Get

    $ResultDir = Join-Path $Root ".tooling/results"
    New-Item -ItemType Directory -Force $ResultDir | Out-Null
    $ResultPath = Join-Path $ResultDir "$AnalysisId.json"
    $Result | ConvertTo-Json -Depth 50 | Set-Content -Path $ResultPath -Encoding UTF8

    Write-Host ""
    Write-Host "Готово."
    Write-Host "Статус: $($Result.status)"
    Write-Host "Items: $($Result.items.Count)"
    Write-Host "Clusters: $($Result.clusters.Count)"
    Write-Host "Errors: $($Result.errors.Count)"
    Write-Host "URL для браузера: $ResultUrl"
    Write-Host "JSON сохранен локально: $ResultPath"

    if ($OpenBrowser) {
        Start-Process $ResultUrl
    }
}
finally {
    Pop-Location
}
