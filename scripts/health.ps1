param(
    [switch]$Wait,
    [int]$TimeoutSeconds = 60
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$HealthUrl = "http://127.0.0.1:8000/health"
$Deadline = (Get-Date).AddSeconds($TimeoutSeconds)

do {
    try {
        $Response = Invoke-RestMethod -Uri $HealthUrl -Method Get
        if ($Response.status -eq "ok") {
            $Response | ConvertTo-Json -Compress
            exit 0
        }
    }
    catch {
        if (-not $Wait) {
            throw
        }
    }

    if (-not $Wait) {
        break
    }

    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $Deadline)

throw "API health endpoint не ответил status=ok за $TimeoutSeconds секунд."
