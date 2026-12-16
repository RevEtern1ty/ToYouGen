# Share runtime paths, process checks and release helpers across launchers.
Set-StrictMode -Version Latest

function Get-ToYouGenReleaseContext {
    param(
        [Parameter(Mandatory = $true)]
        [string]$SourceRoot,
        [string]$DataRoot,
        [switch]$DevelopmentMode
    )

    $source = [System.IO.Path]::GetFullPath($SourceRoot)
    if ([string]::IsNullOrWhiteSpace($DataRoot)) {
        if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
            throw "LOCALAPPDATA is unavailable. Pass -DataRoot with an absolute path."
        }
        $DataRoot = Join-Path $env:LOCALAPPDATA "ToYouGen"
    }
    if (-not [System.IO.Path]::IsPathRooted($DataRoot)) {
        throw "DataRoot must be an absolute path."
    }
    $data = [System.IO.Path]::GetFullPath($DataRoot)
    $volume = [System.IO.Path]::GetPathRoot($data)
    if ($data.TrimEnd('\') -eq $volume.TrimEnd('\')) {
        throw "DataRoot cannot be a drive root."
    }

    $sourcePrefix = $source.TrimEnd('\') + '\'
    $dataPrefix = $data.TrimEnd('\') + '\'
    $overlap = $source.Equals(
        $data,
        [System.StringComparison]::OrdinalIgnoreCase
    ) -or $source.StartsWith(
        $dataPrefix,
        [System.StringComparison]::OrdinalIgnoreCase
    ) -or $data.StartsWith(
        $sourcePrefix,
        [System.StringComparison]::OrdinalIgnoreCase
    )
    if ($overlap -and -not $DevelopmentMode) {
        throw "DataRoot must be separate from the application source."
    }

    $probe = $data
    while (-not (Test-Path -LiteralPath $probe)) {
        $parent = Split-Path -Parent $probe
        if (-not $parent -or $parent -eq $probe) {
            break
        }
        $probe = $parent
    }
    if (Test-Path -LiteralPath $probe) {
        $item = Get-Item -LiteralPath $probe -Force
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            throw "DataRoot cannot traverse a symbolic link or junction: $probe"
        }
    }

    $releaseFile = Join-Path $source "release.json"
    $lockFile = Join-Path $source "requirements-lock.txt"
    $lockChecksumFile = Join-Path $source "requirements-lock.sha256"
    if (-not (Test-Path -LiteralPath $releaseFile -PathType Leaf)) {
        throw "Invalid release source: release.json is missing."
    }
    if (-not (Test-Path -LiteralPath $lockFile -PathType Leaf)) {
        throw "Invalid release source: requirements-lock.txt is missing."
    }
    if (-not (Test-Path -LiteralPath $lockChecksumFile -PathType Leaf)) {
        throw "Invalid release source: requirements-lock.sha256 is missing."
    }
    $release = Get-Content -LiteralPath $releaseFile -Raw | ConvertFrom-Json
    if ([string]$release.release_model -ne "windows-source-bootstrap") {
        throw "Unsupported release model: $($release.release_model)"
    }

    return [pscustomobject]@{
        SourceRoot = $source
        DataRoot = $data
        Python = Join-Path $source ".venv\Scripts\python.exe"
        Requirements = $lockFile
        RequirementsChecksum = $lockChecksumFile
        Version = [string]$release.version
        RuntimeDir = Join-Path $data "runtime"
        LogDir = Join-Path $data "logs"
        PidFile = Join-Path $data "runtime\server.json"
    }
}

function Set-ToYouGenReleaseEnvironment {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$Context
    )

    $env:TOYOUGEN_RUNTIME_ROOT = $Context.DataRoot
    $env:PYTHONUTF8 = "1"
}

function Get-ToYouGenFileSha256 {
    param([Parameter(Mandatory = $true)] [string]$Path)

    # Windows PowerShell may lack the Get-FileHash module in a clean session.
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            $bytes = $algorithm.ComputeHash($stream)
            return [System.BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
        } finally {
            $stream.Dispose()
        }
    } finally {
        $algorithm.Dispose()
    }
}

function Assert-ToYouGenRequirementsLock {
    param([Parameter(Mandatory = $true)] [pscustomobject]$Context)

    $checksumLine = (
        Get-Content -LiteralPath $Context.RequirementsChecksum -TotalCount 1
    ).Trim()
    $expectedHash = ($checksumLine -split "\s+")[0].ToLowerInvariant()
    if ($expectedHash -notmatch "^[0-9a-f]{64}$") {
        throw "requirements-lock.sha256 does not contain a valid SHA-256."
    }
    $actualHash = Get-ToYouGenFileSha256 -Path $Context.Requirements
    if ($actualHash -ne $expectedHash) {
        throw "requirements-lock.txt does not match requirements-lock.sha256."
    }
}

function Repair-ToYouGenProcessPathEnvironment {
    $processPath = $env:Path
    $pathKeys = @(
        [Environment]::GetEnvironmentVariables().Keys |
            Where-Object { $_ -imatch "^path$" }
    )
    if ($pathKeys.Count -gt 1) {
        [Environment]::SetEnvironmentVariable("PATH", $null, "Process")
        [Environment]::SetEnvironmentVariable(
            "Path",
            $processPath,
            "Process"
        )
    }
}

function Initialize-ToYouGenDirectories {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$Context
    )

    foreach ($name in @(
        "config",
        "secrets",
        "projects",
        "outputs",
        "exports",
        "cache",
        "logs",
        "backups",
        "runtime"
    )) {
        New-Item -ItemType Directory -Force -Path (
            Join-Path $Context.DataRoot $name
        ) | Out-Null
    }
}

function Remove-ToYouGenStateFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path
    )

    [System.IO.File]::Delete([System.IO.Path]::GetFullPath($Path))
}

function Test-ToYouGenHealth {
    param(
        [Parameter(Mandatory = $true)]
        [string]$HealthUrl,
        [int]$TimeoutSec = 2
    )

    try {
        $health = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec $TimeoutSec
        return (
            $health.status -eq "READY" -and
            $health.service -eq "toyougen"
        )
    } catch {
        return $false
    }
}

function Copy-ToYouGenLegacyDirectory {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Source,
        [Parameter(Mandatory = $true)]
        [string]$Destination,
        [string[]]$ExcludeNames = @()
    )

    if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
        return
    }
    $unsafe = Get-ChildItem -LiteralPath $Source -Recurse -Force |
        Where-Object {
            $_.Attributes -band [System.IO.FileAttributes]::ReparsePoint
        } |
        Select-Object -First 1
    if ($unsafe) {
        throw "Legacy migration refuses a symbolic link or junction: $($unsafe.FullName)"
    }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $Source -Force) {
        if ($ExcludeNames -contains $item.Name) {
            continue
        }
        $target = Join-Path $Destination $item.Name
        if (Test-Path -LiteralPath $target) {
            throw "Legacy migration refuses to overwrite: $target"
        }
        Copy-Item -LiteralPath $item.FullName -Destination $target -Recurse
    }
}
