# Save a verified project backup from the managed runtime.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [string]$Topic = "",
    [switch]$IncludeExports,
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
$arguments = @("-m", "ui.operator_cli", "backup")
if (-not [string]::IsNullOrWhiteSpace($Topic)) {
    $arguments += @("--topic", $Topic)
}
if ($IncludeExports) {
    $arguments += "--include-exports"
}
Push-Location $SourceRoot
try {
    & $Context.Python @arguments
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
