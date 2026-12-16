# Remove the installed application according to the selected data policy.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [switch]$RemoveEnvironment,
    [switch]$RemoveData,
    [string]$ConfirmDataRoot = "",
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

if (Test-Path -LiteralPath $Context.PidFile -PathType Leaf) {
    & (Join-Path $SourceRoot "stop.ps1") `
        -DataRoot $Context.DataRoot `
        -DevelopmentMode:$DevelopmentMode
    if ($LASTEXITCODE -ne 0) {
        throw "Uninstall stopped because the application could not be stopped safely."
    }
}
$desktop = [Environment]::GetFolderPath("Desktop")
if (-not [string]::IsNullOrWhiteSpace($desktop)) {
    $shortcut = Join-Path $desktop "ToYouGen.lnk"
    if (Test-Path -LiteralPath $shortcut -PathType Leaf) {
        Remove-Item -LiteralPath $shortcut -Force
    }
}
if ($RemoveEnvironment) {
    $environmentPath = Join-Path $SourceRoot ".venv"
    if (Test-Path -LiteralPath $environmentPath -PathType Container) {
        Remove-Item -LiteralPath $environmentPath -Recurse -Force
    }
}
if ($RemoveData) {
    $confirmed = [System.IO.Path]::GetFullPath($ConfirmDataRoot)
    if (-not $confirmed.Equals(
        $Context.DataRoot,
        [System.StringComparison]::OrdinalIgnoreCase
    )) {
        throw "-ConfirmDataRoot must exactly match the resolved DataRoot before deletion."
    }
    if (Test-Path -LiteralPath $Context.DataRoot -PathType Container) {
        $item = Get-Item -LiteralPath $Context.DataRoot -Force
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw "Refusing to remove a linked DataRoot."
        }
        Remove-Item -LiteralPath $Context.DataRoot -Recurse -Force
        Write-Host "Removed application data: $($Context.DataRoot)"
    }
} else {
    Write-Host "Application data was preserved: $($Context.DataRoot)"
}
Write-Host "ToYouGen launcher uninstall completed. The source checkout was preserved."
