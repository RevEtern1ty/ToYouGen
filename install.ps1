[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [ValidateSet("Ask", "Copy", "Skip")]
    [string]$LegacyMode = "Ask",
    [switch]$SkipDependencies,
    [switch]$CreateShortcut,
    [switch]$DevelopmentMode
)

$ErrorActionPreference = "Stop"
$SourceRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
. (Join-Path $SourceRoot "scripts\release_common.ps1")
$Context = Get-ToYouGenReleaseContext `
    -SourceRoot $SourceRoot `
    -DataRoot $DataRoot `
    -DevelopmentMode:$DevelopmentMode
Initialize-ToYouGenDirectories -Context $Context
Set-ToYouGenReleaseEnvironment -Context $Context
$InstallLog = Join-Path $Context.LogDir "install.log"

try {
    if (-not (Test-Path -LiteralPath $Context.Python -PathType Leaf)) {
        $launcher = Get-Command py -ErrorAction SilentlyContinue
        if ($launcher) {
            & $launcher.Source -3 -m venv (Join-Path $SourceRoot ".venv")
        } else {
            $launcher = Get-Command python -ErrorAction SilentlyContinue
            if (-not $launcher) {
                throw "Python 3.10 or newer was not found."
            }
            & $launcher.Source -m venv (Join-Path $SourceRoot ".venv")
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Python environment creation failed with exit code $LASTEXITCODE."
        }
    }

    & $Context.Python -c (
        "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    )
    if ($LASTEXITCODE -ne 0) {
        throw "The Windows source bootstrap requires Python 3.10 or newer."
    }

    $checksumLine = (
        Get-Content -LiteralPath $Context.RequirementsChecksum -TotalCount 1
    ).Trim()
    $expectedHash = ($checksumLine -split "\s+")[0].ToLowerInvariant()
    if ($expectedHash -notmatch "^[0-9a-f]{64}$") {
        throw "requirements-lock.sha256 does not contain a valid SHA-256."
    }
    $actualHash = (
        Get-FileHash -LiteralPath $Context.Requirements -Algorithm SHA256
    ).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) {
        throw "requirements-lock.txt does not match requirements-lock.sha256."
    }

    if (-not $SkipDependencies) {
        & $Context.Python -m pip install `
            --disable-pip-version-check `
            --no-input `
            --require-virtualenv `
            -r $Context.Requirements *>&1 |
            Tee-Object -FilePath $InstallLog -Append
        if ($LASTEXITCODE -ne 0) {
            throw (
                "Dependency installation failed. This Windows source bootstrap " +
                "requires internet access to a Python package index; it is not an " +
                "offline bundle. Check proxy/index access and review $InstallLog."
            )
        }
    }

    $legacyPresent = (
        (Test-Path -LiteralPath (Join-Path $SourceRoot "data")) -or
        (Test-Path -LiteralPath (Join-Path $SourceRoot "output")) -or
        (Test-Path -LiteralPath (Join-Path $SourceRoot "topics.yaml"))
    )
    if ($legacyPresent -and $LegacyMode -eq "Ask") {
        $choice = Read-Host "Copy legacy projects and outputs into the managed data root? [y/N]"
        $LegacyMode = if ($choice -match "^[Yy]") { "Copy" } else { "Skip" }
    }
    if ($legacyPresent -and $LegacyMode -eq "Copy") {
        Copy-ToYouGenLegacyDirectory `
            -Source (Join-Path $SourceRoot "data") `
            -Destination (Join-Path $Context.DataRoot "projects") `
            -ExcludeNames @(".toyougen")
        Copy-ToYouGenLegacyDirectory `
            -Source (Join-Path $SourceRoot "output") `
            -Destination (Join-Path $Context.DataRoot "outputs") `
            -ExcludeNames @(".toyougen")
        Copy-ToYouGenLegacyDirectory `
            -Source (Join-Path $SourceRoot "exports") `
            -Destination (Join-Path $Context.DataRoot "exports")
        Copy-ToYouGenLegacyDirectory `
            -Source (Join-Path $SourceRoot "backups") `
            -Destination (Join-Path $Context.DataRoot "backups")
        $legacyRegistry = Join-Path $SourceRoot "topics.yaml"
        $targetRegistry = Join-Path $Context.DataRoot "projects\topics.yaml"
        if (Test-Path -LiteralPath $legacyRegistry -PathType Leaf) {
            if (Test-Path -LiteralPath $targetRegistry) {
                throw "Legacy migration refuses to overwrite: $targetRegistry"
            }
            Copy-Item -LiteralPath $legacyRegistry -Destination $targetRegistry
        }
    }

    Push-Location $SourceRoot
    try {
        & $Context.Python -m ui.operator_cli migrate
        if ($LASTEXITCODE -ne 0) {
            throw "Application data migration failed."
        }
    } finally {
        Pop-Location
    }

    @{
        application = "ToYouGen"
        version = $Context.Version
        source_root = $Context.SourceRoot
        data_root = $Context.DataRoot
        installed_at = [DateTime]::UtcNow.ToString("o")
        release_model = "windows-source-bootstrap"
    } | ConvertTo-Json | Set-Content `
        -LiteralPath (Join-Path $Context.RuntimeDir "installation.json") `
        -Encoding UTF8

    if ($CreateShortcut) {
        $desktop = [Environment]::GetFolderPath("Desktop")
        $shortcutPath = Join-Path $desktop "ToYouGen.lnk"
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($shortcutPath)
        $shortcut.TargetPath = "powershell.exe"
        $shortcut.Arguments = (
            '-NoProfile -ExecutionPolicy Bypass -File "{0}" -DataRoot "{1}"' -f
            (Join-Path $SourceRoot "start.ps1"),
            $Context.DataRoot
        )
        $shortcut.WorkingDirectory = $SourceRoot
        $shortcut.Save()
    }

    & (Join-Path $SourceRoot "doctor.ps1") `
        -DataRoot $Context.DataRoot `
        -DevelopmentMode:$DevelopmentMode
    if ($LASTEXITCODE -ne 0) {
        throw "Release doctor reported a blocking problem."
    }
    Add-Content -LiteralPath $InstallLog -Value (
        "Installed ToYouGen {0} at {1:o}" -f $Context.Version, [DateTime]::UtcNow
    )
    Write-Host "ToYouGen $($Context.Version) is installed."
    Write-Host "Data root: $($Context.DataRoot)"
    Write-Host "Start with: .\start.ps1"
    exit 0
} catch {
    Add-Content -LiteralPath $InstallLog -Value (
        "INSTALL FAILED: " + $_.Exception.Message
    )
    Write-Error $_.Exception.Message
    exit 1
}
