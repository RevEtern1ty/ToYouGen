# Release Runbook

This runbook is the local release gate for ToYouGen. It assumes a fresh clone
on Windows PowerShell, with the same commands adaptable to other shells by
calling the matching Python executable.

## Fresh Install

From the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
```

If `.venv` points to a moved or removed interpreter, rebuild it:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1 -RecreateVenv
```

The bootstrap must create `.venv`, install `requirements.txt`, and finish with
a green environment doctor.

## Start The UI

Start the local browser UI through the release start script:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-ui.ps1
```

Use a custom bind address when needed:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/start-ui.ps1 -BindHost 127.0.0.1 -Port 8766
```

The script reuses `scripts/bootstrap.ps1`, skips dependency reinstall when
`.venv` already exists, and then runs `python -m ui.app --host <host> --port
<port>`. Use `-RefreshDependencies` after dependency changes and `-OpenBrowser`
when a desktop browser should be opened automatically.

## Release Checks

Run the full unit, integration, contract, and E2E suite:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider
```

Run the Text Factory smoke workflow:

```powershell
$env:PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/smoke.ps1
```

Run the media smoke workflow:

```powershell
$env:PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/smoke-media.ps1
```

Before staging or committing, verify runtime hygiene:

```powershell
git ls-files data output topics.yaml
git diff --check
```

`git ls-files data output topics.yaml` must print nothing. Runtime topic
registries and generated artifacts stay local.

## Migration Verification

For an existing topic, verify the migration path without deleting data:

```powershell
.\.venv\Scripts\python.exe -m cli.main inspect <topic>
.\.venv\Scripts\python.exe -m cli.main health <topic>
.\.venv\Scripts\python.exe -m cli.main status <topic>
```

Opening the topic through the UI should expose revisions, drafts, approvals,
validation state, fact-check state, and provider diagnostics for the current
workspace.

## Backup

Back up local runtime state before a release candidate, a migration, or manual
cleanup:

```powershell
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = "backup-$stamp"
New-Item -ItemType Directory -Path $backup | Out-Null
Copy-Item -LiteralPath topics.yaml -Destination $backup -ErrorAction SilentlyContinue
Copy-Item -LiteralPath data -Destination $backup -Recurse -ErrorAction SilentlyContinue
Copy-Item -LiteralPath output -Destination $backup -Recurse -ErrorAction SilentlyContinue
```

The backup is intentionally outside the tracked source contract. Do not stage
backup folders, `data/`, `output/`, or `topics.yaml`.

## Recovery

To recover a topic from a backup, stop the UI and any running pipeline first,
then restore the matching local files:

```powershell
Copy-Item -LiteralPath backup-<stamp>\topics.yaml -Destination topics.yaml -Force
Copy-Item -LiteralPath backup-<stamp>\data\<topic> -Destination data\<topic> -Recurse -Force
Copy-Item -LiteralPath backup-<stamp>\output\<topic> -Destination output\<topic> -Recurse -Force
.\.venv\Scripts\python.exe -m cli.main inspect <topic>
.\.venv\Scripts\python.exe -m cli.main health <topic>
```

If a topic was only partially restored, keep it out of generation runs until
`inspect`, `health`, and `status` agree that the workspace is readable.
