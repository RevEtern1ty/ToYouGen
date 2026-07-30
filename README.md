# ToYouGen

ToYouGen is a local AI-assisted content production workspace for planning,
generating, reviewing, versioning, and exporting long-form video scripts. It
keeps generated revisions separate from manual drafts, supports explicit
approvals and selective regeneration, and prepares a traceable production
package for voiceover and video editing.

The current release is the **Editable Text Factory MVP**. It is intended for one
local creator who wants model-assisted writing without giving up editorial
control or losing manual changes during regeneration.

## What You Can Do

- Create, inspect, archive, restore, rename, and safely delete projects.
- Edit versioned prompt templates and preview the exact rendered prompt.
- Generate outlines, scene plans, and individual scene scripts.
- Edit drafts with stale-write protection.
- Compare, approve, restore, and explicitly materialize immutable revisions.
- Reorder scenes and regenerate a selected scene without changing unrelated work.
- Assemble a final script from approved scene scripts without overwriting its draft.
- Bind validation and offline fact-check reports to an exact revision and hash.
- Follow persistent jobs, progress, errors, logs, cancellation, and retries.
- Export an approved, traceable first-video production package.
- Complete the normal editorial workflow in the browser UI.

ToYouGen does **not** claim production-ready automatic voice, image, video,
upload, or internet fact verification. The first-video workflow is deliberately
hybrid: export the package, then use tools such as ElevenLabs and DaVinci
Resolve for media production.

## Install

Requirements: Python 3.11 or newer and Git.

```powershell
git clone <repository-url>
cd ToYouGen
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m cli.main doctor --json --strict
```

On macOS or Linux, replace `.\.venv\Scripts\python.exe` with
`.venv/bin/python`.

## Start The Browser Workspace

```powershell
.\.venv\Scripts\python.exe -m ui.app
```

Open `http://127.0.0.1:8765`. The server binds to loopback by default. External
binding is rejected unless `--allow-external` is explicit, and it is not the
recommended single-user setup.

The browser workflow is:

`Projects -> Prompt -> Outline -> Scenes -> Scene Scripts -> Final Script -> Quality -> Export`

The editor uses application services for normal saves, approvals, comparisons,
quality actions, and exports. Internal paths, hashes, and revision IDs are
available in advanced details rather than being the primary workflow.

## First Mock Workflow

```powershell
.\.venv\Scripts\python.exe -m cli.main project create first_video --title "First Video"
```

Add source material to `data/first_video/context.txt`, then generate the first
candidate:

```powershell
.\.venv\Scripts\python.exe -m cli.main regenerate outline first_video --mock
.\.venv\Scripts\python.exe -m cli.main artifact history first_video --kind outline --json
.\.venv\Scripts\python.exe -m cli.main artifact approve first_video --kind outline --target revision --id <revision-id>
```

Continue in the browser to edit and approve each stage. Approval boundaries are
intentional: a full run does not silently approve newly generated content.

Use planning commands before a staged run:

```powershell
.\.venv\Scripts\python.exe -m cli.main run first_video --plan --mock
.\.venv\Scripts\python.exe -m cli.main run first_video --mock --until-step generate_outline
.\.venv\Scripts\python.exe -m cli.main regenerate downstream first_video outline_path --plan --json
```

## Real Local Text Provider

Real text generation supports a local HTTP provider with an Ollama-compatible
request contract. Configure `data/<topic>/config.yaml`:

```yaml
script:
  generation:
    provider: local_http
    endpoint: http://127.0.0.1:11434/api/generate
    model: llama3.1:8b
    timeout_sec: 30
    temperature: 0.7
```

Run `doctor`, verify the endpoint yourself, then invoke a staged command without
`--mock`. Active prompt revisions drive the provider request. The rendered
prompt, raw response, provider/model metadata, configuration hash, and generated
artifact revision are persisted for traceability.

## Editing And Approval Rules

- A generated revision is immutable.
- A draft is editable and records its base revision and hash.
- Saving against an outdated base is rejected instead of overwriting newer work.
- Approval snapshots a draft into a new immutable revision.
- Downstream generation reads approved revisions.
- Regeneration creates a candidate and does not move approvals.
- Upstream approval marks dependent approvals stale.
- `script.txt` and other root files are compatibility mirrors, not source data.
- Compatibility files are written only by an explicit materialize or export action.

Example:

```powershell
.\.venv\Scripts\python.exe -m cli.main artifact materialize first_video --kind final_script
.\.venv\Scripts\python.exe -m cli.main export final-script first_video --format md
```

## Quality And Export

```powershell
.\.venv\Scripts\python.exe -m cli.main quality validate first_video
.\.venv\Scripts\python.exe -m cli.main quality fact-check first_video
.\.venv\Scripts\python.exe -m cli.main quality report first_video --json --strict
.\.venv\Scripts\python.exe -m cli.main export video-package first_video --allow-incomplete
```

The package is written under `exports/<topic>/<export_id>/` and contains the
approved script, scenes, per-scene scripts, prompt history references, rendered
prompts, quality reports, configuration, approval metadata, checksums, and
manual media attachment folders.

Readiness is one of:

- `READY`: quality is current and required manual media is attached.
- `READY_WITH_WARNINGS`: text is ready but manual media is missing.
- `NOT_READY`: approvals or current quality reports are missing.

## CLI Overview

```text
doctor --json --strict
project create|list|inspect|archive|restore|rename|delete
run --plan|--from-step|--until-step
artifact tree|current|stale|diff|history|approve|restore|materialize
prompt list|get|render|save|activate|validate|diff|history|restore|reset
regenerate outline|scene|scene-script|downstream|final-script
quality report|validate|fact-check
job list|status|logs|cancel|retry
config get|set|validate
export final-script|video-package
```

See [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md) for arguments, JSON behavior,
and exit codes.

## Safety And Backups

The application is local and single-user. Keep the UI bound to `127.0.0.1`.
Requests validate Host, Origin, payload size, topic IDs, artifact IDs, scene IDs,
and root containment. Subprocesses use argument arrays and never `shell=True`.
Diagnostics redact credentials and provider secrets.

Before destructive maintenance, back up:

- `topics.yaml`
- `data/<topic>/`
- `output/<topic>/text_factory/`
- `exports/<topic>/`

Project deletion requires `--yes`; use `--dry-run` first.

## Tests

Tests must use an isolated temporary directory, never real topic/output data.

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:TEMP = (Resolve-Path ".pytest-tmp").Path
$env:TMP = $env:TEMP
.\.venv\Scripts\python.exe -m compileall -q cli core exceptions ui tests
.\.venv\Scripts\python.exe -m pytest --collect-only -q --basetemp .pytest-tmp\collect
.\.venv\Scripts\python.exe -m pytest -q --basetemp .pytest-tmp\full
node --check ui\frontend\app.js
```

The release suite includes the 24-step editable acceptance flow, provider prompt
integration, selective regeneration, stale-write conflicts, quality binding,
job persistence, path safety, browser routes, export packaging, and restart
persistence.

## Compatibility Artifacts

Older product adapters still recognize root artifacts and media sidecars. These
are compatibility outputs, not the canonical editable source:

`script.pdf.json`, `audio.json`, `images/image.json`, `video.json`,
`shorts/shorts.json`, and `metadata.json`.

Real media adapters remain outside the Editable Text Factory release boundary.

## Documentation

- [Product overview](docs/PRODUCT_OVERVIEW.md)
- [User guide](docs/USER_GUIDE.md)
- [CLI reference](docs/CLI_REFERENCE.md)
- [Technical decisions](docs/CODE_DECISIONS.md)
- [Release runbook](docs/RELEASE_RUNBOOK.md)
- [Project map](docs/PROJECT_MAP.md)

