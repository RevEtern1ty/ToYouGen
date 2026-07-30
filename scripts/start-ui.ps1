param(
    [string]$BindHost = "127.0.0.1",
    [int]$Port = 8765,
    [switch]$SkipBootstrap,
    [switch]$RefreshDependencies,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BootstrapScript = Join-Path $RepoRoot "scripts\bootstrap.ps1"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Url = "http://${BindHost}:$Port/"

function Write-StartStep {
    param([string]$Message)

    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

Push-Location $RepoRoot

try {
    Write-Host "ToYouGen local UI"
    Write-Host "Repository: $RepoRoot"
    Write-Host "URL: $Url"

    if (-not $SkipBootstrap) {
        $bootstrapArgs = @()
        if ((Test-Path -LiteralPath $VenvPython) -and -not $RefreshDependencies) {
            $bootstrapArgs += "-SkipInstall"
        }

        Write-StartStep "Checking local environment"
        & $BootstrapScript @bootstrapArgs
        if ($LASTEXITCODE -ne 0) {
            throw "Bootstrap failed"
        }
    }

    if (-not (Test-Path -LiteralPath $VenvPython)) {
        throw "Virtual environment Python is missing. Run scripts/bootstrap.ps1 first."
    }

    if ($OpenBrowser) {
        Start-Process $Url
    }

    Write-StartStep "Starting browser UI"
    & $VenvPython -m ui.app --host $BindHost --port $Port
    if ($LASTEXITCODE -ne 0) {
        throw "UI server exited with code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
