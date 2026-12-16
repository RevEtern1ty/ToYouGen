# Check the release and refresh the installed application environment.
[CmdletBinding()]
param(
    [string]$DataRoot = "",
    [switch]$SkipSourceUpdate,
    [switch]$SkipDependencies,
    [switch]$NoRestart,
    [switch]$StartAfterUpdate,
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
Initialize-ToYouGenDirectories -Context $Context
$UpdateLog = Join-Path $Context.LogDir "update.log"
$wasRunning = $false
$oldCommit = $null
$sourceChanged = $false

try {
    if (-not (Test-Path -LiteralPath $Context.Python -PathType Leaf)) {
        throw "ToYouGen is not installed. Run install.ps1 first."
    }
    if (Test-Path -LiteralPath $Context.PidFile -PathType Leaf) {
        $state = Get-Content -LiteralPath $Context.PidFile -Raw | ConvertFrom-Json
        $wasRunning = Test-ToYouGenHealth -HealthUrl $state.health_url
    }

    & (Join-Path $SourceRoot "backup.ps1") `
        -DataRoot $Context.DataRoot `
        -DevelopmentMode:$DevelopmentMode *>&1 |
        Tee-Object -FilePath $UpdateLog -Append
    if ($LASTEXITCODE -ne 0) {
        throw "Pre-update backup failed."
    }
    if ($wasRunning) {
        & (Join-Path $SourceRoot "stop.ps1") `
            -DataRoot $Context.DataRoot `
            -DevelopmentMode:$DevelopmentMode
        if ($LASTEXITCODE -ne 0) {
            throw "Could not stop the running application."
        }
    }

    if (-not $SkipSourceUpdate) {
        $git = Get-Command git -ErrorAction SilentlyContinue
        if (-not $git) {
            throw "Git is unavailable. Use a new release checkout or pass -SkipSourceUpdate."
        }
        Push-Location $SourceRoot
        try {
            $dirty = & $git.Source status --porcelain --untracked-files=no
            if ($LASTEXITCODE -ne 0) {
                throw "Cannot inspect the release checkout."
            }
            if ($dirty) {
                throw "The release checkout has tracked local changes; update refuses to overwrite them."
            }
            $oldCommit = (& $git.Source rev-parse HEAD).Trim()
            & $git.Source pull --ff-only *>&1 |
                Tee-Object -FilePath $UpdateLog -Append
            if ($LASTEXITCODE -ne 0) {
                throw "Source update failed. Review $UpdateLog."
            }
            $newCommit = (& $git.Source rev-parse HEAD).Trim()
            $sourceChanged = $newCommit -ne $oldCommit
        } finally {
            Pop-Location
        }
    }

    Assert-ToYouGenRequirementsLock -Context $Context
    if (-not $SkipDependencies) {
        & $Context.Python -m pip install `
            --disable-pip-version-check `
            -r $Context.Requirements *>&1 |
            Tee-Object -FilePath $UpdateLog -Append
        if ($LASTEXITCODE -ne 0) {
            throw "Dependency update failed. Review $UpdateLog."
        }
    }
    Push-Location $SourceRoot
    try {
        & $Context.Python -m ui.operator_cli migrate *>&1 |
            Tee-Object -FilePath $UpdateLog -Append
        if ($LASTEXITCODE -ne 0) {
            throw "Application data migration failed."
        }
    } finally {
        Pop-Location
    }
    & (Join-Path $SourceRoot "doctor.ps1") `
        -DataRoot $Context.DataRoot `
        -DevelopmentMode:$DevelopmentMode *>&1 |
        Tee-Object -FilePath $UpdateLog -Append
    if ($LASTEXITCODE -ne 0) {
        throw "Post-update doctor reported a blocking problem."
    }

    if (-not $NoRestart -and ($wasRunning -or $StartAfterUpdate)) {
        & (Join-Path $SourceRoot "start.ps1") `
            -DataRoot $Context.DataRoot `
            -DevelopmentMode:$DevelopmentMode
        if ($LASTEXITCODE -ne 0) {
            throw "Updated application could not restart."
        }
    }
    Add-Content -LiteralPath $UpdateLog -Value (
        "Update completed at " + [DateTime]::UtcNow.ToString("o")
    )
    Write-Host "ToYouGen update completed successfully."
    exit 0
} catch {
    $failure = $_.Exception.Message
    Add-Content -LiteralPath $UpdateLog -Value ("UPDATE FAILED: " + $failure)
    if ($sourceChanged -and $oldCommit) {
        try {
            Push-Location $SourceRoot
            & git switch --detach $oldCommit *>&1 |
                Tee-Object -FilePath $UpdateLog -Append
            if ($LASTEXITCODE -eq 0) {
                Write-Warning "Source rollback restored commit $oldCommit in detached mode."
            } else {
                Write-Warning "Automatic source rollback failed; use the commit recorded in $UpdateLog."
            }
        } finally {
            Pop-Location
        }
    }
    Write-Error $failure
    exit 1
}
