# Launch the installed local server and open the browser when it is ready.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [ValidateRange(0, 65535)]
    [int]$Port = 0,
    [switch]$NoBrowser,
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
Repair-ToYouGenProcessPathEnvironment
Initialize-ToYouGenDirectories -Context $Context

if (-not (Test-Path -LiteralPath $Context.Python -PathType Leaf)) {
    throw "ToYouGen is not installed. Run install.ps1 first."
}
if ($Port -eq 0) {
    $Port = [int](& $Context.Python -m ui.operator_cli port)
    if ($LASTEXITCODE -ne 0) {
        throw "Cannot read the configured application port. Run doctor.ps1."
    }
}
$Url = "http://127.0.0.1:$Port/"
$HealthUrl = "http://127.0.0.1:$Port/api/operator/health"

if (Test-Path -LiteralPath $Context.PidFile -PathType Leaf) {
    $existing = Get-Content -LiteralPath $Context.PidFile -Raw | ConvertFrom-Json
    $process = Get-Process -Id $existing.pid -ErrorAction SilentlyContinue
    if ($process -and (Test-ToYouGenHealth -HealthUrl $existing.health_url)) {
        Write-Host "ToYouGen is already running at $($existing.url)"
        if (-not $NoBrowser) {
            Start-Process $existing.url
        }
        exit 0
    }
    if ($process) {
        throw "Recorded process $($existing.pid) is not a healthy ToYouGen server. Run stop.ps1 -ForceRecordedProcess after inspection."
    }
    Remove-ToYouGenStateFile -Path $Context.PidFile
}

$listener = [System.Net.Sockets.TcpListener]::new(
    [System.Net.IPAddress]::Loopback,
    $Port
)
try {
    $listener.Start()
} catch {
    throw "Port $Port is occupied. Choose another port or stop the conflicting application."
} finally {
    $listener.Stop()
}

$stdoutLog = Join-Path $Context.LogDir "server-stdout.log"
$stderrLog = Join-Path $Context.LogDir "server-error.log"
foreach ($path in @($stdoutLog, $stderrLog)) {
    if ((Test-Path -LiteralPath $path) -and (Get-Item $path).Length -gt 5242880) {
        Move-Item -LiteralPath $path -Destination ($path + ".previous") -Force
    }
}
$server = Start-Process -FilePath $Context.Python `
    -ArgumentList @("-m", "ui.app", "--host", "127.0.0.1", "--port", "$Port") `
    -WorkingDirectory $SourceRoot `
    -RedirectStandardOutput $stdoutLog `
    -RedirectStandardError $stderrLog `
    -WindowStyle Hidden `
    -PassThru

@{
    pid = $server.Id
    port = $Port
    url = $Url
    health_url = $HealthUrl
    source_root = $Context.SourceRoot
    version = $Context.Version
    started_at = [DateTime]::UtcNow.ToString("o")
} | ConvertTo-Json | Set-Content -LiteralPath $Context.PidFile -Encoding UTF8

$ready = $false
for ($attempt = 0; $attempt -lt 80; $attempt++) {
    if (Test-ToYouGenHealth -HealthUrl $HealthUrl -TimeoutSec 1) {
        $ready = $true
        break
    }
    Start-Sleep -Milliseconds 250
}
if (-not $ready) {
    Stop-Process -Id $server.Id -ErrorAction SilentlyContinue
    Remove-ToYouGenStateFile -Path $Context.PidFile
    throw "ToYouGen did not become ready. Review $stderrLog."
}

Write-Host "ToYouGen $($Context.Version) is ready at $Url"
Write-Host "Data: $($Context.DataRoot)"
Write-Host "Logs: $($Context.LogDir)"
if (-not $NoBrowser) {
    Start-Process $Url
}
