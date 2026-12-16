# Start ToYouGen directly from a development checkout.
[CmdletBinding()]
param(
    [ValidateRange(0, 65535)]
    [int]$Port = 0,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$RuntimeRoot = Join-Path $RepoRoot "output\.toyougen"
$LogRoot = Join-Path $RuntimeRoot "logs"
$PidFile = Join-Path $RuntimeRoot "server.json"

if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    throw "The local environment is missing. Run setup_toyougen.ps1 once, then start again."
}

New-Item -ItemType Directory -Force -Path $LogRoot | Out-Null
if ($Port -eq 0) {
    $Port = [int](& $VenvPython -m ui.operator_cli port)
}
$Url = "http://127.0.0.1:$Port/"
$HealthUrl = "http://127.0.0.1:$Port/api/operator/health"

if (Test-Path -LiteralPath $PidFile -PathType Leaf) {
    $Existing = Get-Content -LiteralPath $PidFile -Raw | ConvertFrom-Json
    $ExistingProcess = Get-Process -Id $Existing.pid -ErrorAction SilentlyContinue
    if ($ExistingProcess) {
        try {
            $Health = Invoke-RestMethod -Uri $Existing.health_url -TimeoutSec 2
            if ($Health.status -eq "READY") {
                Write-Host "ToYouGen is already running at $($Existing.url)"
                if (-not $NoBrowser) {
                    Start-Process $Existing.url
                }
                return
            }
        } catch {
            throw "A recorded ToYouGen process is running but not healthy. Run stop_toyougen.ps1 before retrying."
        }
    }
    Remove-Item -LiteralPath $PidFile -Force
}

$Listener = [System.Net.Sockets.TcpListener]::new(
    [System.Net.IPAddress]::Loopback,
    $Port
)
try {
    $Listener.Start()
} catch {
    throw "Port $Port is occupied. Choose another port with -Port or stop the conflicting application."
} finally {
    $Listener.Stop()
}

$StdoutLog = Join-Path $LogRoot "server.log"
$StderrLog = Join-Path $LogRoot "server-error.log"
# Some shells expose both Path and PATH. Windows PowerShell cannot pass that
# duplicate pair through Start-Process, so keep one process-local key.
$ProcessPath = $env:Path
$PathKeys = @(
    [Environment]::GetEnvironmentVariables().Keys |
        Where-Object { $_ -imatch "^path$" }
)
if ($PathKeys.Count -gt 1) {
    [Environment]::SetEnvironmentVariable("PATH", $null, "Process")
    [Environment]::SetEnvironmentVariable("Path", $ProcessPath, "Process")
}
$Server = Start-Process -FilePath $VenvPython `
    -ArgumentList @("-m", "ui.app", "--host", "127.0.0.1", "--port", "$Port") `
    -WorkingDirectory $RepoRoot `
    -RedirectStandardOutput $StdoutLog `
    -RedirectStandardError $StderrLog `
    -WindowStyle Hidden `
    -PassThru

@{
    pid = $Server.Id
    port = $Port
    url = $Url
    health_url = $HealthUrl
    started_at = [DateTime]::UtcNow.ToString("o")
} | ConvertTo-Json | Set-Content -LiteralPath $PidFile -Encoding UTF8

$Ready = $false
for ($Attempt = 0; $Attempt -lt 60; $Attempt++) {
    try {
        $Health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 1
        if ($Health.status -eq "READY") {
            $Ready = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 250
    }
}

if (-not $Ready) {
    Stop-Process -Id $Server.Id -ErrorAction SilentlyContinue
    throw "ToYouGen did not become ready. Review $StderrLog."
}

Write-Host "ToYouGen is ready at $Url"
Write-Host "Logs: $LogRoot"
if (-not $NoBrowser) {
    Start-Process $Url
}
