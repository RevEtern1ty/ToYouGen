# Diagnose the development checkout and its Python environment.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    throw "The local environment is missing. Run setup_toyougen.ps1 first."
}

Push-Location $RepoRoot
try {
    & $VenvPython -m ui.operator_cli doctor
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
