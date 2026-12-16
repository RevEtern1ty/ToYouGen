# Stop the server started from the development checkout.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RuntimeRoot = Join-Path $RepoRoot "output\.toyougen"
$PidFile = Join-Path $RuntimeRoot "server.json"

if (-not (Test-Path -LiteralPath $PidFile -PathType Leaf)) {
    Write-Host "ToYouGen is not running."
    return
}

$State = Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json
$Process = Get-Process -Id $State.pid -ErrorAction SilentlyContinue
if ($Process) {
    try {
        Invoke-RestMethod -Uri "http://127.0.0.1:$($State.port)/api/operator/shutdown" `
            -Method Post `
            -ContentType "application/json" `
            -Body "{}" `
            -TimeoutSec 3 | Out-Null
    } catch {
        Write-Warning "Graceful shutdown did not respond; stopping the recorded process."
        Stop-Process -Id $State.pid
    }
    for ($Attempt = 0; $Attempt -lt 40; $Attempt++) {
        if (-not (Get-Process -Id $State.pid -ErrorAction SilentlyContinue)) {
            break
        }
        Start-Sleep -Milliseconds 250
    }
    if (Get-Process -Id $State.pid -ErrorAction SilentlyContinue) {
        Stop-Process -Id $State.pid
    }
}

Remove-Item -LiteralPath $PidFile -Force
Write-Host "ToYouGen stopped."
