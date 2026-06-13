param(
    [Parameter(Mandatory = $true)]
    [string]$AnalysisId
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Response = Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/analysis-runs/$AnalysisId" `
    -Method Get

$Response | ConvertTo-Json -Depth 10
