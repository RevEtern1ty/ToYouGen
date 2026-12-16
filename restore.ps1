# Restore a project from a verified runtime backup.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern("^[A-Za-z0-9_.-]+\.tygbackup$")]
    [string]$BackupId,
    [string]$DataRoot = "",
    [string]$SourceTopic = "",
    [string]$TargetTopic = "",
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
    throw "ToYouGen is not installed. Run install.ps1 first."
}
$arguments = @("-m", "ui.operator_cli", "restore", $BackupId)
if (-not [string]::IsNullOrWhiteSpace($SourceTopic)) {
    $arguments += @("--source-topic", $SourceTopic)
}
if (-not [string]::IsNullOrWhiteSpace($TargetTopic)) {
    $arguments += @("--target-topic", $TargetTopic)
}
Push-Location $SourceRoot
try {
    & $Context.Python @arguments
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
