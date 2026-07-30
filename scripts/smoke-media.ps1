param(
    [string]$Topic = "smoke_media_test"
)

$ErrorActionPreference = "Stop"

$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$TopicOutput = Join-Path $RepoRoot "output\$Topic"
$RequiredArtifacts = @(
    "script.txt",
    "script_validation.json",
    "audio.mp3",
    "audio.json",
    "images\image.json",
    "video.mp4",
    "video.json",
    "shorts\shorts.json",
    "metadata.json",
    "script.md",
    "script.pdf",
    "script.pdf.json",
    "pipeline_result.json"
)
$VersionedSidecars = @(
    "audio.json",
    "images\image.json",
    "video.json",
    "shorts\shorts.json",
    "metadata.json",
    "script.pdf.json"
)

function Write-SmokeStep {
    param([string]$Message)

    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Write-SmokePass {
    param([string]$Message)

    Write-Host "PASS: $Message" -ForegroundColor Green
}

function Write-SmokeFail {
    param([string]$Message)

    Write-Host "FAIL: $Message" -ForegroundColor Red
}

function Invoke-SmokeCommand {
    param(
        [string]$Name,
        [string[]]$Arguments
    )

    Write-SmokeStep $Name
    Write-Host "    $Python -m cli.main $($Arguments -join ' ')"

    $outputLines = & $Python -m cli.main @Arguments 2>&1
    $exitCode = $LASTEXITCODE
    $output = ($outputLines | Out-String).TrimEnd()

    if ($output) {
        Write-Host $output
    }

    if ($exitCode -ne 0) {
        Write-SmokeFail "$Name exited with code $exitCode"
        throw "$Name failed"
    }

    Write-SmokePass $Name
}

function Assert-SmokePathExists {
    param(
        [string]$Name,
        [string]$Path
    )

    if (Test-Path $Path) {
        Write-SmokePass $Name
        return
    }

    Write-SmokeFail $Name
    throw "Expected path to exist: $Path"
}

function Assert-SidecarSchemaVersion {
    param(
        [string]$RelativePath
    )

    $path = Join-Path $TopicOutput $RelativePath
    $data = Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($data.schema_version -eq 1) {
        Write-SmokePass "$RelativePath schema_version=1"
        return
    }

    Write-SmokeFail "$RelativePath schema_version"
    throw "Expected schema_version=1 in $RelativePath"
}

Push-Location $RepoRoot

try {
    Write-Host "ToYouGen media smoke test"
    Write-Host "Topic: $Topic"
    Write-Host "Mode: mock"
    Write-Host "Product: all"

    Invoke-SmokeCommand `
        -Name "Delete existing media smoke topic" `
        -Arguments @("delete", "topic", $Topic, "--yes")

    Invoke-SmokeCommand `
        -Name "Initialize media smoke topic" `
        -Arguments @("init", $Topic, "--title", "Media Smoke Test", "--status", "approved")

    Invoke-SmokeCommand `
        -Name "Run mock all-product pipeline" `
        -Arguments @("run", $Topic, "--mock", "--product", "all", "--fail-fast")

    foreach ($artifact in $RequiredArtifacts) {
        Assert-SmokePathExists `
            -Name "$artifact created" `
            -Path (Join-Path $TopicOutput $artifact)
    }

    foreach ($sidecar in $VersionedSidecars) {
        Assert-SidecarSchemaVersion -RelativePath $sidecar
    }

    Write-Host ""
    Write-SmokePass "Media smoke test completed"
    exit 0
}
catch {
    Write-Host ""
    Write-SmokeFail "Media smoke test failed"
    Write-Host $_.Exception.Message
    exit 1
}
finally {
    Pop-Location
}
