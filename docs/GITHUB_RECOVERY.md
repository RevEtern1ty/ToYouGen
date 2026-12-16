# ToYouGen GitHub Recovery

This runbook restores the ToYouGen source repository and its published Git
history after loss of a local checkout. It does not restore machine-local user
data.

## Trusted remote

```text
https://github.com/RevEtern1ty/ToYouGen.git
```

Verify the remote after cloning:

```powershell
git remote get-url origin
git ls-remote origin
```

Do not continue if the URL is different from the trusted remote above.

## Historical Step 25 recovery point

For the integrated application, use the [current main setup](../README.md)
with Python 3.11 or newer. The remaining steps reproduce the earlier milestone.

| Item | Value |
| --- | --- |
| Milestone branch | `Development-step-25-full-project-audit-hardening` |
| Recovery tag | `step25-audit-qualified` |
| Audited application baseline | `785a10e85e50464a59fc4601703e682e0f6d10dc` |

The annotated tag is the immutable authority for the exact final recovery
commit. The recovery documentation and Git qualification report are committed
after the audited application baseline, so resolve the final SHA from the tag
rather than assuming the baseline is the tag target:

```powershell
git fetch origin --tags --prune
git rev-list -n 1 step25-audit-qualified
git rev-parse origin/Development-step-25-full-project-audit-hardening
```

Both commands must print the same 40-character commit SHA. The tag annotation
also records the target used by the qualification.

## Recover after losing the local repository

Run these commands in PowerShell on a Windows machine with Git, Python 3.10 or
newer, and internet access to the configured Python package index:

```powershell
Set-Location C:\Path\Where\You\Keep\Source
git clone https://github.com/RevEtern1ty/ToYouGen.git ToYouGen
Set-Location .\ToYouGen
git fetch --all --tags --prune
git checkout --detach step25-audit-qualified
$expected = git rev-list -n 1 step25-audit-qualified
$actual = git rev-parse HEAD
if ($actual -ne $expected) { throw "Recovery SHA mismatch: $actual != $expected" }
git status --short --branch
```

Detached checkout is intentional for verification. To continue development
without moving a published milestone, create a new branch from the checkpoint:

```powershell
git switch -c Development-step-26-<descriptive-name> step25-audit-qualified
```

Never commit new work directly to a detached checkout.

## Bootstrap and qualify the recovered source

The supported delivery is a Windows source bootstrap, not an offline bundle.
The installer verifies `requirements-lock.txt`, creates `.venv`, installs the
exact dependencies, initializes a managed data root, migrates it, and runs
Doctor.

Use a new data directory for recovery qualification so an existing user data
root is not modified:

```powershell
$qualificationRoot = Join-Path $env:TEMP ("toyougen-recovery-" + [guid]::NewGuid())
$dataRoot = Join-Path $qualificationRoot "runtime"
$testRoot = Join-Path $qualificationRoot "pytest"
New-Item -ItemType Directory -Path $qualificationRoot | Out-Null

powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 `
  -DataRoot $dataRoot `
  -LegacyMode Skip

.\.venv\Scripts\python.exe -m compileall -q core cli ui scripts tests
Get-ChildItem .\ui\frontend -Filter *.js | ForEach-Object {
  node --check $_.FullName
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
.\.venv\Scripts\python.exe .\scripts\check_repository_language.py
.\.venv\Scripts\python.exe -m pytest -q -rs -p no:cacheprovider `
  --basetemp $testRoot
```

The JavaScript syntax gate requires Node.js. It is a development/CI gate; Node
is not required to run the Python application. Paid OpenAI and ElevenLabs
smokes, the opt-in local visual-provider smoke, and real FFmpeg integration may
skip unless their explicit external prerequisites are installed and authorized.
Do not authorize paid calls merely to restore source code.

Start the recovered application against the isolated data root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 `
  -DataRoot $dataRoot `
  -Port 8877 `
  -NoBrowser
Invoke-RestMethod http://127.0.0.1:8877/api/operator/health
powershell -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1 `
  -DataRoot $dataRoot
```

An acceptable local status is `READY` or `READY_WITH_WARNINGS`. A warning about
missing FFmpeg is expected on a host where FFmpeg and ffprobe have not been
installed.

## Recover a historical milestone

The milestone branches are preservation points, not branches to rewrite. For
example:

```powershell
git fetch origin --prune
git switch --detach origin/Development-step-22-etsy-repurpose-studio
git switch --detach origin/Development-step-23-repurpose-quality-ux-hardening
git switch --detach origin/Development-step-24-digital-product-engine-2.0
```

Inspect a milestone before using it:

```powershell
git rev-parse HEAD
git log -1 --decorate --oneline
git status --short --branch
```

## Verify repository integrity

```powershell
git fsck --full
git diff --check step25-audit-qualified
$tagSha = git rev-list -n 1 step25-audit-qualified
$remoteSha = git ls-remote --heads origin `
  Development-step-25-full-project-audit-hardening |
  ForEach-Object { ($_ -split "\s+")[0] }
if ($tagSha -ne $remoteSha) { throw "Remote Step 25 does not match recovery tag" }
```

The GitHub branch page shows only refs that have been pushed. A local commit
writes an object and advances a branch only in the local repository. The command
`git push origin <branch>` publishes that branch ref to GitHub. Therefore a
committed milestone can be absent from GitHub until its branch is pushed.

## What GitHub does not restore

GitHub protects tracked source files, commit history, published branches, and
published tags. It does not protect the following machine-local state:

- `%LOCALAPPDATA%\ToYouGen\projects` and its project registry;
- `%LOCALAPPDATA%\ToYouGen\outputs`, generated media, previews, and renders;
- `%LOCALAPPDATA%\ToYouGen\exports` and customer delivery packages;
- `%LOCALAPPDATA%\ToYouGen\backups` unless the backup files are copied off the
  machine;
- local logs, caches, runtime/process records, and installation metadata;
- API keys, DPAPI-protected secrets, provider credentials, and local consent or
  qualification state;
- repository-local ignored legacy data such as `data`, `output`, `exports`, and
  `topics.yaml`;
- the Python environment, downloaded packages, Node.js, FFmpeg, ffprobe, or
  other installed tools.

Use ToYouGen's `backup.ps1` for project backups and copy the resulting
`.tygbackup` files to a separately secured off-machine location. Treat source
recovery and user/project-data recovery as separate backup plans. Never upload
private project data or secrets to the source repository merely to make them
off-machine.

## Dangerous commands to avoid

Do not use these as recovery shortcuts:

- `git reset --hard` when uncommitted work has not been inspected and preserved;
- `git clean -fd` or `git clean -fdx` on an unknown checkout;
- `git push --force` or `git push --force-with-lease` on milestone history;
- rebasing or squashing published milestone branches;
- deleting local or remote branches before their unique commits are inventoried;
- deleting or moving a published recovery tag.

Fetch, inspect exact SHAs, and create a new branch when continued work is
required.
