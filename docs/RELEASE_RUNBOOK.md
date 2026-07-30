# Release Runbook

## Preconditions

- Work only from a clean integration worktree.
- Preserve dirty work in named backup refs and stashes.
- Do not delete recovery refs or stashes.
- Do not run tests against real `data`, `output`, or `exports`.
- Never force push or rewrite public history.

## Validation

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
New-Item -ItemType Directory -Force .pytest-tmp | Out-Null
$env:TEMP = (Resolve-Path .pytest-tmp).Path
$env:TMP = $env:TEMP
.\.venv\Scripts\python.exe -m compileall -q cli core exceptions ui tests
.\.venv\Scripts\python.exe -m pytest --collect-only -q --basetemp .pytest-tmp\collect
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp\full
.\.venv\Scripts\python.exe -m pytest -q tests\test_text_factory_mvp_e2e.py
node --check ui\frontend\app.js
git diff --check
```

Start the UI on loopback, verify project open/save/approve/regenerate/quality/
export, and inspect desktop and mobile layouts.

## Git Gate

Check status, conflict markers, accidental binaries, runtime files, secrets,
large files, branch topology, local main, and origin/main. Create a dated backup
branch before changing main. Integrate with a normal merge and rerun the full
validation on the resulting main commit.

## Release Smoke

1. Run `doctor --json --strict`.
2. Create a temporary project.
3. Generate an outline in mock mode.
4. Confirm it is unapproved.
5. Complete the browser editable flow.
6. Validate and fact-check the approved final revision.
7. Export a video package and inspect `manifest.json`.
8. Restart the UI and verify workspace/job state.
9. Delete the temporary project with the explicit confirmed command.

## Rollback

Do not reset shared branches. Preserve the failing state, use the dated backup
branch to identify the previous commit, and apply a normal revert or corrective
commit after diagnosis.

