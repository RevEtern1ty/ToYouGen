# Exercise installation and launch from a clean Windows source archive.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ArchivePath,
    [Parameter(Mandatory = $true)]
    [string]$ChecksumPath,
    [Parameter(Mandatory = $true)]
    [string]$WorkingRoot,
    [Parameter(Mandatory = $true)]
    [ValidateSet("CleanVM", "SameHostIsolatedRoot")]
    [string]$QualificationContext,
    [string]$FFmpegPath = "",
    [string]$FFprobePath = "",
    [ValidateRange(1024, 65535)]
    [int]$Port = 8879
)

$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT") {
    throw "Windows source-bootstrap qualification must run on Windows."
}
if (
    [string]::IsNullOrWhiteSpace($FFmpegPath) -xor
    [string]::IsNullOrWhiteSpace($FFprobePath)
) {
    throw "FFmpegPath and FFprobePath must be supplied together."
}
if (-not [string]::IsNullOrWhiteSpace($FFmpegPath)) {
    $env:TOYOUGEN_FFMPEG_PATH = (Resolve-Path -LiteralPath $FFmpegPath).Path
    $env:TOYOUGEN_FFPROBE_PATH = (Resolve-Path -LiteralPath $FFprobePath).Path
}

$archive = (Resolve-Path -LiteralPath $ArchivePath).Path
$checksum = (Resolve-Path -LiteralPath $ChecksumPath).Path
$work = [System.IO.Path]::GetFullPath($WorkingRoot)
if (Test-Path -LiteralPath $work) {
    $existing = @(Get-ChildItem -Force -LiteralPath $work)
    if ($existing.Count -ne 0) {
        throw "WorkingRoot must be a new or empty qualification directory."
    }
} else {
    New-Item -ItemType Directory -Path $work | Out-Null
}

$expectedFields = (
    Get-Content -LiteralPath $checksum -Raw -Encoding ASCII
).Trim() -split "\s+"
if ($expectedFields.Count -ne 2) {
    throw "The checksum file must contain a SHA-256 and exact archive filename."
}
if ($expectedFields[1] -ne [System.IO.Path]::GetFileName($archive)) {
    throw "The checksum filename does not match the selected archive."
}
. (Join-Path $PSScriptRoot "release_common.ps1")
$actualHash = Get-ToYouGenFileSha256 -Path $archive
if ($actualHash -ne $expectedFields[0].ToLowerInvariant()) {
    throw "The release archive SHA-256 does not match."
}

$extractRoot = Join-Path $work "extracted"
Expand-Archive -LiteralPath $archive -DestinationPath $extractRoot
$sourceRoots = @(Get-ChildItem -LiteralPath $extractRoot -Directory)
if ($sourceRoots.Count -ne 1) {
    throw "The release archive must contain exactly one top-level directory."
}
$source = $sourceRoots[0].FullName
$systemPython = Get-Command python -ErrorAction SilentlyContinue
if (-not $systemPython) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if (-not $launcher) {
        throw "Python 3.11 or newer is required."
    }
    $systemPythonPath = $launcher.Source
    $systemPythonArguments = @("-3")
} else {
    $systemPythonPath = $systemPython.Source
    $systemPythonArguments = @()
}

$packageVerification = Join-Path $work "package-verification.json"
& $systemPythonPath @systemPythonArguments `
    (Join-Path $source "scripts\verify_release_package.py") `
    --archive $archive `
    --checksum $checksum `
    --json-output $packageVerification
if ($LASTEXITCODE -ne 0) {
    throw "Release package verification failed."
}

$dataRoot = Join-Path $work "runtime"
& (Join-Path $source "install.ps1") `
    -DataRoot $dataRoot `
    -LegacyMode Skip
if ($LASTEXITCODE -ne 0) {
    throw "Fresh source-bootstrap installation failed."
}

$python = Join-Path $source ".venv\Scripts\python.exe"
$env:TOYOUGEN_RUNTIME_ROOT = $dataRoot
$env:PYTHONDONTWRITEBYTECODE = "1"
& (Join-Path $source "doctor.ps1") -DataRoot $dataRoot
if ($LASTEXITCODE -ne 0) {
    throw "Doctor failed after installation."
}

& $python -m cli.main init qualification_probe `
    --title "Qualification probe" `
    --status draft
if ($LASTEXITCODE -ne 0) {
    throw "Qualification project creation failed."
}
& (Join-Path $source "backup.ps1") `
    -DataRoot $dataRoot `
    -Topic qualification_probe
if ($LASTEXITCODE -ne 0) {
    throw "Qualification backup failed."
}
$backup = Get-ChildItem `
    -LiteralPath (Join-Path $dataRoot "backups") `
    -Filter "qualification_probe-*.tygbackup" `
    -File |
    Sort-Object LastWriteTimeUtc -Descending |
    Select-Object -First 1
if (-not $backup) {
    throw "Qualification backup artifact was not found."
}
& (Join-Path $source "restore.ps1") `
    -DataRoot $dataRoot `
    -BackupId $backup.Name `
    -TargetTopic qualification_probe_restored
if ($LASTEXITCODE -ne 0) {
    throw "Qualification restore failed."
}

$health = $null
try {
    & (Join-Path $source "start.ps1") `
        -DataRoot $dataRoot `
        -Port $Port `
        -NoBrowser
    if ($LASTEXITCODE -ne 0) {
        throw "Qualification first launch failed."
    }
    $health = Invoke-RestMethod `
        -Uri "http://127.0.0.1:$Port/api/operator/health" `
        -Method Get `
        -TimeoutSec 10
} finally {
    & (Join-Path $source "stop.ps1") -DataRoot $dataRoot
}
$healthStatus = [string]$health.status
if ($healthStatus.ToUpperInvariant() -notin @("READY", "READY_WITH_WARNINGS")) {
    throw "The launched application did not return an acceptable health status."
}

Push-Location $source
try {
    $mediaReport = Join-Path $work "real-media.xml"
    & $python -m pytest -q -p no:cacheprovider `
        tests/test_real_ffmpeg_rendering.py `
        --junitxml $mediaReport
    if ($LASTEXITCODE -ne 0) {
        throw "Real FFmpeg qualification failed."
    }
    [xml]$mediaXml = Get-Content -LiteralPath $mediaReport -Raw
    $mediaSkips = @($mediaXml.SelectNodes("//testcase/skipped")).Count
    if ($mediaSkips -ne 0) {
        throw "Real FFmpeg qualification skipped $mediaSkips test(s)."
    }

    $goldenReport = Join-Path $work "golden-export.xml"
    & $python -m pytest -q -p no:cacheprovider `
        tests/test_browser_mvp_export.py `
        --junitxml $goldenReport
    if ($LASTEXITCODE -ne 0) {
        throw "Golden browser export qualification failed."
    }

    $fullReport = Join-Path $work "full-suite.xml"
    & $python -m pytest -q -p no:cacheprovider `
        --junitxml $fullReport
    if ($LASTEXITCODE -ne 0) {
        throw "Full clean-root test suite failed."
    }
} finally {
    Pop-Location
}

[xml]$fullXml = Get-Content -LiteralPath $fullReport -Raw
$fullCases = @($fullXml.SelectNodes("//testcase"))
$fullSkipped = @($fullXml.SelectNodes("//testcase/skipped"))
$result = [ordered]@{
    status = "passed"
    qualification_context = $QualificationContext
    clean_machine_verified = $QualificationContext -eq "CleanVM"
    performed_at_utc = [DateTime]::UtcNow.ToString("o")
    archive = [System.IO.Path]::GetFileName($archive)
    archive_sha256 = $actualHash
    package_verification = "passed"
    install = "passed"
    doctor = "passed"
    first_launch_health = $healthStatus
    backup_restore = "passed"
    real_ffmpeg_tests = "passed_without_skips"
    media_tool_source = if (
        [string]::IsNullOrWhiteSpace($FFmpegPath)
    ) { "resolver_or_path" } else { "explicit_external_pair" }
    golden_export = "passed"
    full_tests = $fullCases.Count
    full_skipped = $fullSkipped.Count
    provider_state = "no_live_provider_calls"
    working_root = $work
}
$resultPath = Join-Path $work "clean-machine-qualification.json"
$result | ConvertTo-Json -Depth 6 |
    Set-Content -LiteralPath $resultPath -Encoding UTF8
$result | ConvertTo-Json -Depth 6
