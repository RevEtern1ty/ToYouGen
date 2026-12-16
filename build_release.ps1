# Build the Windows source archive and its checksum.
[CmdletBinding()]
param(
    [string]$OutputDirectory = ""
)

$ErrorActionPreference = "Stop"
$SourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $SourceRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "The build environment is missing. Run install.ps1 first."
}
$git = Get-Command git -ErrorAction SilentlyContinue
if (-not $git) {
    throw "Git is required to enumerate the exact release source set."
}
Push-Location $SourceRoot
try {
    & $git.Source diff --quiet
    $workingDirty = $LASTEXITCODE -ne 0
    & $git.Source diff --cached --quiet
    $indexDirty = $LASTEXITCODE -ne 0
    if ($workingDirty -or $indexDirty) {
        throw "Release packaging requires a clean tracked worktree."
    }
    if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
        $OutputDirectory = Join-Path $SourceRoot "dist"
    } elseif (-not [System.IO.Path]::IsPathRooted($OutputDirectory)) {
        $OutputDirectory = [System.IO.Path]::GetFullPath(
            (Join-Path $SourceRoot $OutputDirectory)
        )
    }
    & $Python (Join-Path $SourceRoot "scripts\build_release.py") `
        --source $SourceRoot `
        --output $OutputDirectory
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
