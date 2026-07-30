param(
    [string]$Topic = "smoke_test"
)

$ErrorActionPreference = "Stop"

$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$TopicOutput = Join-Path $RepoRoot "output\$Topic"
$TopicData = Join-Path $RepoRoot "data\$Topic"
$BackupDir = Join-Path $RepoRoot "output\.smoke_backups"
$ExportDir = Join-Path $RepoRoot "output\.smoke_exports\$Topic"
$YoutubeExportDir = Join-Path $RepoRoot "output\.smoke_exports\$Topic-youtube"
$PromptSourceDir = Join-Path $TopicData "prompt_sources"
$PromptSourcePath = Join-Path $PromptSourceDir "outline.txt"
$EditableSourceDir = Join-Path $TopicData "editable_sources"
$EditableScriptPath = Join-Path $EditableSourceDir "script.txt"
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

function Assert-SmokeFileContains {
    param(
        [string]$Name,
        [string]$Path,
        [string]$Pattern
    )

    if ((Test-Path $Path) -and ((Get-Content -LiteralPath $Path -Raw) -match $Pattern)) {
        Write-SmokePass $Name
        return
    }

    Write-SmokeFail $Name
    throw "Expected file to match pattern: $Path | $Pattern"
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

    New-Item -ItemType Directory -Force -Path $PromptSourceDir | Out-Null
    Set-Content -LiteralPath $PromptSourcePath -Encoding UTF8 -Value @"
SMOKE CUSTOM OUTLINE PROMPT
Topic: {topic}
Context:
{context_text}
Facts:
{facts_text}
"@

    Invoke-SmokeCommand `
        -Name "Activate custom outline prompt" `
        -Arguments @("prompt", "activate", $Topic, "outline", "--file", "data/$Topic/prompt_sources/outline.txt")

    $promptHistoryResult = Invoke-SmokeCommand `
        -Name "Show outline prompt revision history" `
        -Arguments @("prompt", "history", $Topic, "outline", "--json")

    $promptHistoryJson = $promptHistoryResult.Output | ConvertFrom-Json
    $promptRevision = @(
        $promptHistoryJson.revisions |
            Where-Object { $_.event -eq "import" } |
            Select-Object -First 1
    )
    if ($promptRevision.Count -eq 0) {
        Write-SmokeFail "Outline prompt import revision exists"
        throw "Expected outline prompt import revision"
    }
    Write-SmokePass "Outline prompt import revision exists"

    Invoke-SmokeCommand `
        -Name "Restore outline prompt revision" `
        -Arguments @("prompt", "restore", $Topic, "outline", $promptRevision[0].revision_id)

    Invoke-SmokeCommand `
        -Name "Validate prompt templates" `
        -Arguments @("prompt", "validate", $Topic, "outline")

    Invoke-SmokeCommand `
        -Name "Set topic config leaf" `
        -Arguments @("config", "set", $Topic, "pipeline.fail_fast", "true")

    Invoke-SmokeCommand `
        -Name "Diff active outline prompt" `
        -Arguments @("prompt", "diff", $Topic, "outline")

    Invoke-SmokeCommand `
        -Name "Show mock run plan" `
        -Arguments @("run", $Topic, "--mock", "--product", "text", "--plan")

    Invoke-SmokeCommand `
        -Name "Run mock pipeline" `
        -Arguments @("run", $Topic, "--mock", "--product", "text", "--fail-fast")

    foreach ($artifact in $RequiredArtifacts) {
        Assert-SmokePathExists `
            -Name "$artifact created" `
            -Path (Join-Path $TopicOutput $artifact)
    }

    $renderedPrompt = Get-ChildItem `
        -LiteralPath (Join-Path $TopicOutput "text_generation\prompts") `
        -Filter "outline_*.txt" |
        Sort-Object Name |
        Select-Object -Last 1

    if (-not $renderedPrompt) {
        Write-SmokeFail "Rendered outline prompt exists"
        throw "Expected rendered outline prompt"
    }

    Assert-SmokeFileContains `
        -Name "Custom outline prompt affected generation" `
        -Path $renderedPrompt.FullName `
        -Pattern "SMOKE CUSTOM OUTLINE PROMPT"

    Invoke-SmokeCommand `
        -Name "Show artifact inventory" `
        -Arguments @("artifact", "current", $Topic, "--product", "text")

    Invoke-SmokeCommand `
        -Name "Show stale artifact report" `
        -Arguments @("artifact", "stale", $Topic, "--product", "text")

    Invoke-SmokeCommand `
        -Name "Show quality report" `
        -Arguments @("quality", "report", $Topic)

    Invoke-SmokeCommand `
        -Name "Show recent job records" `
        -Arguments @("job", "list", "--limit", "5")

    Invoke-SmokeCommand `
        -Name "Create topic backup package" `
        -Arguments @("topic", "backup", $Topic, "--dir", "output/.smoke_backups", "--include-output")

    $topicBackups = @(
        Get-ChildItem `
            -LiteralPath $BackupDir `
            -Filter "$Topic-*.toyougen-topic.zip" `
            -ErrorAction SilentlyContinue
    )
    if ($topicBackups.Count -eq 0) {
        Write-SmokeFail "Topic backup package created"
        throw "Expected topic backup package under $BackupDir"
    }
    Write-SmokePass "Topic backup package created"

    New-Item -ItemType Directory -Force -Path $EditableSourceDir | Out-Null
    Set-Content -LiteralPath $EditableScriptPath -Encoding UTF8 -Value @"
SMOKE APPROVED EDIT script body with enough stable words for validation.
"@

    Invoke-SmokeCommand `
        -Name "Import edited script draft" `
        -Arguments @("artifact", "import", $Topic, "script_path", "--to", "draft", "--file", "data/$Topic/editable_sources/script.txt")

    Invoke-SmokeCommand `
        -Name "Approve edited script" `
        -Arguments @("artifact", "approve", $Topic, "script_path")

    $historyResult = Invoke-SmokeCommand `
        -Name "Show editable script revision history" `
        -Arguments @("artifact", "history", $Topic, "script_path", "--json")

    $historyJson = $historyResult.Output | ConvertFrom-Json
    $draftRevision = @(
        $historyJson.revisions |
            Where-Object { $_.event -eq "import" -and $_.state -eq "draft" } |
            Select-Object -First 1
    )
    if ($draftRevision.Count -eq 0) {
        Write-SmokeFail "Editable script import revision exists"
        throw "Expected editable script import revision"
    }
    Write-SmokePass "Editable script import revision exists"

    Invoke-SmokeCommand `
        -Name "Restore edited script revision to draft" `
        -Arguments @("artifact", "restore", $Topic, "script_path", $draftRevision[0].revision_id, "--to", "draft")

    Invoke-SmokeCommand `
        -Name "Diff legacy and approved script" `
        -Arguments @("artifact", "diff", $Topic, "script_path", "--from", "legacy", "--to", "approved")

    Invoke-SmokeCommand `
        -Name "Publish approved script" `
        -Arguments @("artifact", "publish", $Topic, "script_path", "--from", "approved")

    Assert-SmokeFileContains `
        -Name "Approved script published to legacy output" `
        -Path (Join-Path $TopicOutput "script.txt") `
        -Pattern "SMOKE APPROVED EDIT"

    Invoke-SmokeCommand `
        -Name "Plan downstream regeneration from edited script" `
        -Arguments @("regenerate", "downstream", $Topic, "script_path", "--mock", "--product", "text", "--plan")

    Invoke-SmokeCommand `
        -Name "Regenerate downstream from edited script" `
        -Arguments @("regenerate", "downstream", $Topic, "script_path", "--mock", "--product", "text", "--fail-fast")

    Assert-SmokePathExists `
        -Name "script_validation.json regenerated" `
        -Path (Join-Path $TopicOutput "script_validation.json")

    Assert-SmokePathExists `
        -Name "claims.json regenerated after edited script" `
        -Path (Join-Path $TopicOutput "claims.json")

    Assert-SmokePathExists `
        -Name "script_fact_report.json regenerated after edited script" `
        -Path (Join-Path $TopicOutput "script_fact_report.json")

    Invoke-SmokeCommand `
        -Name "Show refreshed quality report" `
        -Arguments @("quality", "report", $Topic)

    Invoke-SmokeCommand `
        -Name "Build text export package" `
        -Arguments @("export", "package", $Topic, "--profile", "text", "--dir", "output/.smoke_exports/$Topic", "--yes")

    Assert-SmokePathExists `
        -Name "export_manifest.json created" `
        -Path (Join-Path $ExportDir "export_manifest.json")

    Assert-SmokePathExists `
        -Name "publish checklist created" `
        -Path (Join-Path $ExportDir "PUBLISH_CHECKLIST.md")

    Invoke-SmokeCommand `
        -Name "Run mock video pipeline" `
        -Arguments @("run", $Topic, "--mock", "--product", "video", "--fail-fast")

    Assert-SmokePathExists `
        -Name "video.mp4 created" `
        -Path (Join-Path $TopicOutput "video.mp4")

    Assert-SmokePathExists `
        -Name "subtitles.srt created" `
        -Path (Join-Path $TopicOutput "subtitles.srt")

    Assert-SmokePathExists `
        -Name "metadata.json created" `
        -Path (Join-Path $TopicOutput "metadata.json")

    Invoke-SmokeCommand `
        -Name "Build youtube export package" `
        -Arguments @("export", "package", $Topic, "--profile", "youtube", "--dir", "output/.smoke_exports/$Topic-youtube", "--yes")

    Assert-SmokePathExists `
        -Name "youtube export manifest created" `
        -Path (Join-Path $YoutubeExportDir "export_manifest.json")

    Assert-SmokePathExists `
        -Name "youtube publish checklist created" `
        -Path (Join-Path $YoutubeExportDir "PUBLISH_CHECKLIST.md")

    Assert-SmokePathExists `
        -Name "youtube subtitles packaged" `
        -Path (Join-Path $YoutubeExportDir "youtube/subtitles.srt")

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
