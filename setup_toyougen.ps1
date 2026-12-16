# Prepare the Python environment for a development checkout.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$Requirements = Join-Path $RepoRoot "requirements.txt"
$RuntimeRoot = Join-Path $RepoRoot "output\.toyougen"
$LogRoot = Join-Path $RuntimeRoot "logs"

New-Item -ItemType Directory -Force -Path $LogRoot | Out-Null
$SetupLog = Join-Path $LogRoot "setup.log"

if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    $PythonCommand = Get-Command py -ErrorAction SilentlyContinue
    if ($PythonCommand) {
        & $PythonCommand.Source -3 -m venv (Join-Path $RepoRoot ".venv") *>&1 |
            Tee-Object -FilePath $SetupLog
    } else {
        $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
        if (-not $PythonCommand) {
            throw "Python 3.11 or newer was not found. Install Python, then rerun setup_toyougen.ps1."
        }
        & $PythonCommand.Source -m venv (Join-Path $RepoRoot ".venv") *>&1 |
            Tee-Object -FilePath $SetupLog
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Python environment creation failed. Review $SetupLog."
    }
}

& $VenvPython -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "ToYouGen requires Python 3.11 or newer. If .venv uses an older Python, rename that folder and run setup_toyougen.ps1 again."
}

& $VenvPython -m pip install --disable-pip-version-check -r $Requirements *>&1 |
    Tee-Object -FilePath $SetupLog -Append
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed. Review $SetupLog."
}

Write-Host "ToYouGen setup is complete. Run start_toyougen.cmd for daily use."
