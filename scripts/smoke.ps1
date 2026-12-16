# Run a local batch smoke test with disposable project data.
param(
    [string]$Topic = "smoke_test"
)

$ErrorActionPreference = "Stop"

$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$TopicOutput = Join-Path $RepoRoot "output\$Topic"
$RequiredArtifacts = @(
    "facts.yaml",
    "outline.json",
    "scenes.json",
    "scene_scripts.json",
    "script.txt",
    "script_validation.json",
    "claims.json",
    "script_fact_report.json",
    "pipeline_result.json"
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

    return [pscustomobject]@{
        Name = $Name
        ExitCode = $exitCode
        Output = $output
    }
}

function Assert-SmokeOutputContains {
    param(
        [string]$Name,
        [string]$Output,
        [string]$Pattern
    )

    if ($Output -match $Pattern) {
        Write-SmokePass $Name
        return
    }

    Write-SmokeFail $Name
    throw "Expected command output to match pattern: $Pattern"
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

function Assert-SmokePathMissing {
    param(
        [string]$Name,
        [string]$Path
    )

    if (-not (Test-Path $Path)) {
        Write-SmokePass $Name
        return
    }

    Write-SmokeFail $Name
    throw "Expected path to be missing: $Path"
}

Push-Location $RepoRoot

try {
    Write-Host "ToYouGen backend smoke test"
    Write-Host "Topic: $Topic"
    Write-Host "Mode: mock"

    Invoke-SmokeCommand `
        -Name "Delete existing test topic" `
        -Arguments @("delete", "topic", $Topic, "--yes")

    Invoke-SmokeCommand `
        -Name "Initialize test topic" `
        -Arguments @("init", $Topic, "--title", "Smoke Test", "--status", "approved")

    Invoke-SmokeCommand `
        -Name "Run mock pipeline" `
        -Arguments @("run", $Topic, "--mock", "--product", "text", "--fail-fast")

    foreach ($artifact in $RequiredArtifacts) {
        Assert-SmokePathExists `
            -Name "$artifact created" `
            -Path (Join-Path $TopicOutput $artifact)
    }

    $secondRun = Invoke-SmokeCommand `
        -Name "Run mock pipeline again for skip/resume behavior" `
        -Arguments @("run", $Topic, "--mock", "--product", "text", "--fail-fast")

    Assert-SmokeOutputContains `
        -Name "Second run reported skipped steps" `
        -Output $secondRun.Output `
        -Pattern "\bSKIP\b|skipped"

    Invoke-SmokeCommand `
        -Name "Show status" `
        -Arguments @("status", $Topic)

    Invoke-SmokeCommand `
        -Name "Show health" `
        -Arguments @("health", $Topic)

    Invoke-SmokeCommand `
        -Name "Show config" `
        -Arguments @("config", $Topic)

    Invoke-SmokeCommand `
        -Name "Clean fact_check_script step" `
        -Arguments @("clean", $Topic, "--step", "fact_check_script")

    Assert-SmokePathMissing `
        -Name "claims.json cleaned" `
        -Path (Join-Path $TopicOutput "claims.json")

    Assert-SmokePathMissing `
        -Name "script_fact_report.json cleaned" `
        -Path (Join-Path $TopicOutput "script_fact_report.json")

    Invoke-SmokeCommand `
        -Name "Run mock pipeline after fact-check clean" `
        -Arguments @("run", $Topic, "--mock", "--product", "text", "--fail-fast")

    Assert-SmokePathExists `
        -Name "claims.json regenerated" `
        -Path (Join-Path $TopicOutput "claims.json")

    Assert-SmokePathExists `
        -Name "script_fact_report.json regenerated" `
        -Path (Join-Path $TopicOutput "script_fact_report.json")

    Write-Host ""
    Write-SmokePass "Smoke test completed"
    exit 0
}
catch {
    Write-Host ""
    Write-SmokeFail "Smoke test failed"
    Write-Host $_.Exception.Message
    exit 1
}
finally {
    Pop-Location
}
