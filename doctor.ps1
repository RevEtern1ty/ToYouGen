# Check the installed environment and managed runtime.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [switch]$ExportSupport,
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

if (-not (Test-Path -LiteralPath $Context.Python -PathType Leaf)) {
    Write-Error "The release environment is missing. Run install.ps1."
    exit 1
}
Push-Location $SourceRoot
try {
    & $Context.Python -m ui.operator_cli release-info
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    & $Context.Python -m ui.operator_cli doctor
    $doctorExit = $LASTEXITCODE
    if ($ExportSupport) {
        & $Context.Python -m ui.operator_cli support-bundle
        if ($LASTEXITCODE -ne 0) {
            exit $LASTEXITCODE
        }
    }
    exit $doctorExit
} finally {
    Pop-Location
}
