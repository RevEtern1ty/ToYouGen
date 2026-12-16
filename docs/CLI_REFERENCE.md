# ToYouGen CLI guide

Run commands in the environment from the [setup instructions](../README.md#command-line).
The browser and CLI share a project registry when they use the same
`TOYOUGEN_RUNTIME_ROOT`. An absolute runtime path keeps project data separate
from the checkout. The default Windows launcher uses `%LOCALAPPDATA%\ToYouGen`.
Pass the same directory to the launcher with `-DataRoot` if you use a custom path.

| Storage | Managed runtime | Checkout without a runtime variable |
| --- | --- | --- |
| Registry | `projects/topics.yaml` | `topics.yaml` |
| Inputs | `projects/<id>/` | `data/<id>/` |
| Generated files and history | `outputs/<id>/` | `output/<id>/` |

Run `python -m cli.main --help` for all groups. Add `--help` after a group
or action for its arguments. Commands that return JSON keep diagnostics on
standard error. Check the process exit code before using a result.

## Approve a revision

Start with the [local example](../README.md#try-a-local-project). Inspect the
outline in the browser first. To approve a specific revision in PowerShell,
copy its `revision_id` from the history into the prompt.

```powershell
$revision = Read-Host "Reviewed outline revision ID"
python -m cli.main artifact approve hub --kind outline --target revision --id $revision
python -m cli.main artifact current hub --kind outline
python -m cli.main artifact stale hub
```

Continue with `regenerate scene-plan hub --mock`. A generated revision remains
available in history while you edit a draft. Approving a draft creates an
immutable snapshot. To examine an older revision as a draft without changing
the approval, use `artifact restore` with `--revision` and `--no-approve`.
An existing draft requires its current `--expected-draft-sha` to avoid
overwriting edits from another session.

| Operation | Usage |
| --- | --- |
| Change a title and keep the project ID | `project rename hub "Bicycle hub maintenance"` |
| Inspect the effective settings | `config get hub --json` |
| Review available template versions | `prompt history hub --stage outline` |
| Validate a scene plan prompt | `prompt validate hub --stage scenes` |
| Preview affected outputs | `regenerate downstream hub script_path --plan` |
| Inspect a job | `job status <job_id>` or `jobs logs <job_id> --tail 10` |
| Preview removal without deleting data | `project delete hub --dry-run` |

Prefix the table entries with `python -m cli.main`. The `job` and `jobs`
groups refer to the same persistent records. `job retry` requires `--yes`
and supports eligible mock operations. It creates a new job linked to the
original. Reading job status does not interrupt an active worker.

## Quality and delivery

For a project with an approved final script, run the following checks and
export a standalone Markdown copy.

```sh
python -m cli.main quality validate hub
python -m cli.main quality fact-check hub
python -m cli.main quality report hub --strict
python -m cli.main export final-script hub --format md
```

The evidence check uses local sources. It cannot establish the truth of a
claim independently. Strict reporting returns code 4 if required evidence is
missing, stale or unsuccessful. A standalone script can be exported as `txt`,
`md` or `json`. Select a saved version with `--target revision --revision <id>`.

Use `production readiness hub` to inspect video blockers without exporting.
After rendering, `export video-package hub` applies the production checks.
If required inputs are missing, the command returns code 4. With
`--allow-incomplete`, it reports the blockers and returns success without
creating an incomplete package. When ready, the same command writes the package.

## Transfer a project

```sh
python -m cli.main topic export hub --file hub.tygbackup --include-output
python -m cli.main topic import --file hub.tygbackup --topic hub_copy --yes
```

The export refuses to overwrite an existing file. Use `topic backup hub`
to generate a timestamped name in the configured backup directory. Both
commands include project inputs by default. Add `--include-output` to
retain generated history. The portable package excludes separately published
exports. Use the [operator backup tools](RELEASE_BACKUP.md) for a wider backup.

Restore to the original ID in a fresh runtime with
`python -m cli.main topic restore --file hub.tygbackup --yes`. The service
checks member paths and checksums and rejects occupied destinations.
Specifying a different `--topic` creates a draft copy of the inputs and resets
generated state because stored revisions belong to the original project ID.

## Import Text Factory history

Use this one-time import for the earlier checkout format that stored
`artifact.json` records under `output/<id>/text_factory/artifacts/`. Keep the
original checkout intact. Stop writers and keep a backup. This example assumes
a sibling folder named `ToYouGen-old` containing `topics.yaml`, `data` and
`output` and an existing project named `hub`. Choose an unused destination
outside that folder.

```powershell
$source = (Resolve-Path ..\ToYouGen-old).Path
$target = Join-Path (Split-Path $PWD.Path) "ToYouGen-import-hub"
python -m cli.main project import-legacy hub --source $source --destination $target
if ($LASTEXITCODE -ne 0) { throw "Import failed. Check the source and destination." }
$env:TOYOUGEN_RUNTIME_ROOT = $target
python -m ui.operator_cli migrate
python -m cli.main production inspect hub
```

The importer copies one project's inputs, text revisions, current drafts
and revision approvals. It validates records before publishing the new
directory. Snapshot mutable approvals in the old application first. Inspect
scene references and review readiness before regenerating downstream content.
Provider credentials, job logs, prompt history, media and previous delivery
packages remain in the old checkout. To open the imported workspace on Windows
use `.\start.ps1 -DataRoot $target`. For further projects, use a fresh destination
and move a verified backup into your chosen runtime.

## Batch pipeline

Use a separate topic for compatibility runs. The following commands need no
provider key. The plan previews work, and the next command runs an inclusive
range ending at script assembly.

```sh
python -m cli.main init batch_demo --title "A local example"
python -m cli.main run batch_demo --mock --product text --plan
python -m cli.main run batch_demo --mock --product text --from-step validate_topic --until-step assemble_script
python -m cli.main run batch_demo --mock --product all
python -m cli.main status batch_demo
```

`--resume-from auto` finds the first incomplete step. A change to the input
fingerprint can require a fresh run. The same range options work with a
cluster. The `text` product covers writing, `etsy` adds Markdown and PDF, and
`video` exercises mock media. `all` combines the compatibility products.
For a real render, follow the [production guide](BROWSER_MVP_FIRST_VIDEO.md).
