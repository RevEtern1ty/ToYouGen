# Stop the local server owned by the selected runtime.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [switch]$ForceRecordedProcess,
    [switch]$DevelopmentMode
)

$ErrorActionPreference = "Stop"
$SourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $SourceRoot "scripts\release_common.ps1")
$Context = Get-ToYouGenReleaseContext `
    -SourceRoot $SourceRoot `
    -DataRoot $DataRoot `
    -DevelopmentMode:$DevelopmentMode
Set-ToYouGenReleaseEnvironment -Context $Context

if (-not (Test-Path -LiteralPath $Context.PidFile -PathType Leaf)) {
    Write-Host "ToYouGen is not running."
    exit 0
}
$state = Get-Content -LiteralPath $Context.PidFile -Raw | ConvertFrom-Json
$process = Get-Process -Id $state.pid -ErrorAction SilentlyContinue
if (-not $process) {
    Remove-ToYouGenStateFile -Path $Context.PidFile
    Write-Host "Removed stale server state; ToYouGen was not running."
    exit 0
}

if (Test-ToYouGenHealth -HealthUrl $state.health_url) {
    Invoke-RestMethod `
        -Uri "http://127.0.0.1:$($state.port)/api/operator/shutdown" `
        -Method Post `
        -ContentType "application/json" `
        -Body "{}" `
        -TimeoutSec 3 | Out-Null
} elseif ($ForceRecordedProcess) {
    Stop-Process -Id $state.pid
} else {
    throw "Recorded process $($state.pid) did not identify as ToYouGen. Inspect it, then use -ForceRecordedProcess only if it is safe."
}

for ($attempt = 0; $attempt -lt 40; $attempt++) {
    if (-not (Get-Process -Id $state.pid -ErrorAction SilentlyContinue)) {
        break
    }
    Start-Sleep -Milliseconds 250
}
if (Get-Process -Id $state.pid -ErrorAction SilentlyContinue) {
    if (-not $ForceRecordedProcess) {
        throw "Graceful shutdown timed out. Retry with -ForceRecordedProcess after checking PID $($state.pid)."
    }
    Stop-Process -Id $state.pid
}
Remove-ToYouGenStateFile -Path $Context.PidFile
Write-Host "ToYouGen stopped."
