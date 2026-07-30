param(
    [string]$Python = "",
    [switch]$RecreateVenv,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

function Write-BootstrapStep {
    param([string]$Message)

    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Resolve-BasePython {
    if (-not [string]::IsNullOrWhiteSpace($Python)) {
        return [pscustomobject]@{
            Executable = $Python
            PrefixArguments = @()
        }
    }

    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        return [pscustomobject]@{
            Executable = $pyLauncher.Source
            PrefixArguments = @("-3")
        }
    }

    $pythonCommand = Get-Command python -ErrorAction Stop
    return [pscustomobject]@{
        Executable = $pythonCommand.Source
        PrefixArguments = @()
    }
}

function Invoke-BasePython {
    param(
        [object]$Command,
        [string[]]$Arguments
    )

    $allArguments = @()
    $allArguments += $Command.PrefixArguments
    $allArguments += $Arguments

    & $Command.Executable @allArguments
    if ($LASTEXITCODE -ne 0) {
        throw "Python command failed: $($Arguments -join ' ')"
    }
}

Push-Location $RepoRoot

try {
    Write-Host "ToYouGen bootstrap"
    Write-Host "Repository: $RepoRoot"

    $basePython = Resolve-BasePython
    Write-Host "Base Python: $($basePython.Executable) $($basePython.PrefixArguments -join ' ')"

    if ($RecreateVenv -and (Test-Path -LiteralPath $VenvDir)) {
        $resolvedVenv = (Resolve-Path -LiteralPath $VenvDir).Path
        if (-not $resolvedVenv.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "Refusing to remove virtualenv outside repository: $resolvedVenv"
        }

        Write-BootstrapStep "Removing existing .venv"
        Remove-Item -LiteralPath $resolvedVenv -Recurse -Force
    }

    if (-not (Test-Path -LiteralPath $VenvPython)) {
        Write-BootstrapStep "Creating virtual environment"
        Invoke-BasePython -Command $basePython -Arguments @("-m", "venv", ".venv")
    }

    if (-not (Test-Path -LiteralPath $VenvPython)) {
        throw "Virtual environment Python was not created: $VenvPython"
    }

    Write-Host "Virtualenv Python: $VenvPython"

    if (-not $SkipInstall) {
        Write-BootstrapStep "Installing requirements"
        & $VenvPython -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) {
            throw "Dependency installation failed"
        }
    }

    Write-BootstrapStep "Running environment doctor"
    & $VenvPython -m cli.main doctor
    if ($LASTEXITCODE -ne 0) {
        throw "Environment doctor failed"
    }

    Write-Host ""
    Write-Host "Bootstrap completed" -ForegroundColor Green
}
finally {
    Pop-Location
}
