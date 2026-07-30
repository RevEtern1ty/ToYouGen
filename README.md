# ToYouGen

ToYouGen is a Python content-production pipeline with a CLI, a local browser UI,
and a small Tk desktop UI. The current stable boundary is text-first: the system
can create topic inputs, run a deterministic mock pipeline, run a real text
pipeline through a configured local HTTP provider, validate generated scripts,
create Etsy document outputs, and produce mock-only video/media artifacts.

The project is intentionally built as an engineering system rather than a demo
script. It emphasizes explicit contracts, reproducible local runs, safe file
operations, and observable pipeline state.

## Current Status

Implemented and stable:

- Topic registry and lifecycle states.
- Product-aware pipeline execution for `text`, `etsy`, `video`, and `all`.
- Deterministic mock mode for local development and tests.
- Real text generation through a configured local HTTP provider.
- Structured text artifacts: outline, scene plan, scene scripts, final script.
- Offline script validation and local evidence fact-check reports.
- Etsy Markdown/PDF generation with sidecar metadata.
- Mock-only audio, image, video, shorts, subtitles, and metadata outputs.
- Local browser UI and Tk UI wrappers that call the CLI.
- Safe delete, clean, update, lock, health, inspect, config, queue, and doctor
  commands.
- Machine-readable environment doctor via `doctor --json`.
- Non-mutating run planning via `run <topic> --plan`.
- Controlled partial runs via `run <topic> --from-step ... --until-step ...`.
- Active prompt templates in `data/<topic>/prompts/` that override the built-in
  outline, scene-plan, and scene-script prompts during generation.
- Prompt template revision snapshots with `prompt history` and `prompt restore`.
- Editable text artifacts: import draft/approved outline, scenes, scene
  scripts, or final script; approve drafts; diff draft/approved/legacy; and
  explicitly publish back to legacy `output/<topic>/` files.
- Editable artifact revision snapshots with `artifact history` and
  `artifact restore`.
- Downstream regeneration from a changed/published artifact via
  `regenerate downstream`.
- Effective config JSON, validation, and safe leaf updates via
  `config get/validate/set`.
- Portable topic packages via `topic export/import/backup/restore`, including
  optional generated output.
- Publish/export readiness checks and package directories via `export readiness`
  and `export package`, with a manifest, profile-specific deliverable checks,
  and a publish handoff checklist.
- Artifact visibility via `artifact tree/current/stale`.
- Quality visibility via `quality report --json`.
- Persistent UI command job records under `output/.jobs/` with CLI access via
  `job list/status/logs/cancel/retry`.

Not implemented yet:

- Real TTS, image generation, video rendering, and shorts rendering.
- Richer browser revision timeline, dependency-aware stale reasons, and
  regeneration scopes.
- Richer prompt template comparison UI.
- Full background job queue, server-sent log streaming, and richer recovery.
- User-facing product UI for non-developers.
- Publishing/upload integrations.

## Quick Start

Requirements:

- Python 3.11+
- Git
- PowerShell, Bash, or another terminal

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Check the environment:

```powershell
python -m cli.main doctor
python -m cli.main doctor --json --strict
```

Create a topic:

```powershell
python -m cli.main init demo_topic --title "Demo Topic" --status approved
```

Preview the run plan without writing generated output:

```powershell
python -m cli.main run demo_topic --mock --product text --plan
```

Run the mock text pipeline:

```powershell
python -m cli.main run demo_topic --mock --product text
```

Start the local browser UI:

```powershell
python -m ui.app
```

By default, use mock mode for local development. A real text run requires a
topic config with `script.generation.provider: local_http` and a reachable local
HTTP endpoint.

## Main CLI Commands

All commands are run from the repository root:

```powershell
python -m cli.main <command>
```

Topic and lifecycle:

- `list`
- `init <topic> [--title <title>] [--status <status>] [--niche <niche>] [--cluster <cluster>] [--episode <number>] [--overwrite]`
- `status <topic>`
- `set-status <topic> <status>`
- `delete topic <topic> --yes`
- `topic export <topic> --file <path.zip> [--include-output] [--json]`
- `topic backup <topic> [--dir backups] [--include-output] [--json]`
- `topic import --file <path.zip> [--topic <new_topic>] [--yes] [--json]`
- `topic restore --file <path.zip> [--topic <topic>] [--yes] [--json]`

Diagnostics and planning:

- `doctor`
- `doctor --json`
- `doctor --json --strict`
- `job list [--json] [--limit <n>]`
- `job status <job_id> [--json]`
- `job logs <job_id> [--stream all|stdout|stderr] [--tail <lines>] [--json]`
- `job cancel <job_id> [--json]`
- `job retry <job_id> [--yes] [--json]`
- `config <topic>`
- `config get <topic> [--json]`
- `config validate <topic> [--json]`
- `config set <topic> <dot.key> <yaml-scalar-value> [--json]`
- `inspect <topic> [--product text|etsy|video|all]`
- `health <topic> [--product text|etsy|video|all]`
- `run <topic> --plan [--mock] [--product text|etsy|video|all] [--resume-from <step|auto>] [--from-step <step>] [--until-step <step>]`
- `artifact tree [--product text|etsy|video|all] [--json]`
- `artifact current <topic> [--product text|etsy|video|all] [--json]`
- `artifact stale <topic> [--product text|etsy|video|all] [--json]`
- `artifact thumbnail <topic> --file <relative-image-path> [--json]`
- `artifact editable <topic> <outline_path|scenes_path|scene_scripts_path|script_path> [--json]`
- `artifact import <topic> <artifact_key> --to draft|approved --file <path> [--json]`
- `artifact approve <topic> <artifact_key> [--json]`
- `artifact diff <topic> <artifact_key> --from legacy|draft|approved --to legacy|draft|approved [--json]`
- `artifact publish <topic> <artifact_key> [--from draft|approved] [--product text|etsy|video|all] [--json]`
- `artifact history <topic> <artifact_key> [--json]`
- `artifact restore <topic> <artifact_key> <revision_id> --to draft|approved [--json]`
- `prompt validate <topic> [outline|scene_plan|scene_script] [--json]`
- `prompt diff <topic> <outline|scene_plan|scene_script> [--json]`
- `prompt activate <topic> <outline|scene_plan|scene_script> --file <path> [--json]`
- `prompt import <topic> <outline|scene_plan|scene_script> --file <path> [--json]`
- `prompt export <topic> <outline|scene_plan|scene_script> --file <path> [--json]`
- `prompt history <topic> <outline|scene_plan|scene_script> [--json]`
- `prompt restore <topic> <outline|scene_plan|scene_script> <revision_id> [--json]`
- `regenerate downstream <topic> <artifact_key> [--plan] [--json] [--mock] [--product text|etsy|video|all]`
- `quality report <topic> [--json] [--strict]`
- `export readiness <topic> [--profile text|youtube] [--allow-missing] [--json]`
- `export package <topic> --dir <path> [--profile text|youtube] [--allow-missing] [--yes] [--json]`

`artifact current` reports whether known output files are complete, missing,
incomplete, current, or stale relative to the last run provenance.
`quality report` summarizes `script.txt`, `script_validation.json`, and
`script_fact_report.json`; `--strict` treats warning-level fact-check reports as
failures.
`config validate` checks the merged effective config from defaults, app config,
optional local config, and topic config; JSON output is intended for UI/CI.
`config set` updates a known leaf key inside `data/<topic>/config.yaml`, parses
the value as a YAML scalar, validates the resulting effective config, and
restores the original file if validation fails.
`job list/status/logs/cancel/retry` reads persistent UI command records from
`output/.jobs/`. UI command responses include `job_id`; `cancel` requests
termination for a still-running process when its pid is known and records the
request for recovery after restart. The browser Jobs tab can poll job logs
through a read-only snapshot endpoint without creating extra job records.
`topic export` writes a portable ZIP with `data/<topic>/` and, when requested,
`output/<topic>/`. `topic backup` creates a timestamped ZIP under the selected
backup directory. `topic import` can clone a package into a new topic id, and
`topic restore` can overwrite an existing topic only with `--yes`; package
extraction rejects unsafe archive paths before writing files.
`prompt activate` and `prompt import` copy a validated plain-text template into
`data/<topic>/prompts/<purpose>.txt`; the next generation run renders that
template instead of the built-in prompt. Template variables use Python-style
braces, for example `{topic}`, `{context_text}`, `{facts_text}`,
`{outline_json}`, and `{scene_json}`. Literal JSON braces in custom templates
must be escaped as `{{` and `}}`.
Each prompt import writes a revision snapshot under
`data/<topic>/prompts/revisions/<purpose>/`; `prompt restore` validates and
reactivates a selected revision.
`artifact publish` is the explicit bridge from editable state back to legacy
pipeline files. It supports `outline_path`, `scenes_path`,
`scene_scripts_path`, and `script_path`, with draft/approved copies stored under
`data/<topic>/editable_artifacts/<artifact_key>/`. Structured JSON publishes
also update the matching `text_generation/*_selected.json` mirror. After
publishing an edited artifact, the publish report includes a downstream
regeneration plan for the selected product. Use its `plan_command_tail` to
preview dependent steps, then its `run_command_tail` to clean and rebuild only
downstream outputs. For an edited final script in the `text` product, this
refreshes `validate_script` and `fact_check_script` while preserving the
published `script.txt`.
Each import, approval, publish, and restore writes a revision snapshot under
`data/<topic>/editable_artifacts/<artifact_key>/revisions/`, so a previous text
artifact version can be restored into draft or approved state by revision id.
`export readiness` checks the same profile deliverables without writing a
package. `export package` builds a directory containing copied deliverables,
`export_manifest.json`, and `PUBLISH_CHECKLIST.md`. The `text` profile requires
the final script and quality artifacts. The `youtube` profile additionally
requires video, metadata, and subtitles. Mock video runs now generate
`subtitles.srt` with a `subtitles.json` sidecar so package readiness can detect
stale subtitle files. YouTube packages document the current manual thumbnail
step when no thumbnail is attached. Use `artifact thumbnail <topic> --file
<relative-image-path>` to convert an operator-provided image into the
first-class `thumbnail_path` artifact (`thumbnail.jpg` plus `thumbnail.json`);
YouTube export packages then copy it to `youtube/thumbnail.jpg` and update the
handoff checklist.

Execution:

- `run <topic> [--mock] [--product text|etsy|video|all] [--dry-run]`
- `run <topic> [--resume-from <step|auto>] [--from-step <step>] [--until-step <step>]`
- `run --cluster <cluster> [--mock] [--product text|etsy|video|all]`
- `queue add <topic>`
- `queue list`
- `queue run [--mock] [--product text|etsy|video|all]`
- `queue clear`

Maintenance:

- `clean <topic> --step <step>`
- `clean <topic> --all`
- `update <topic> --step <step> [--mock] [--product text|etsy|video|all]`
- `update-file <topic> --file <artifact> [--mock] [--product text|etsy|video|all]`
- `lock <topic> --step <step>`
- `unlock <topic> --step <step>`
- `lock <topic> --artifact <artifact>`
- `unlock <topic> --artifact <artifact>`
- `locks <topic>`

## Pipeline Flow

The default product is `text`. Its step order is:

1. `validate_topic`
2. `fact_check`
3. `generate_outline`
4. `generate_scenes`
5. `generate_scene_scripts`
6. `assemble_script`
7. `validate_script`
8. `fact_check_script`

Product extensions:

- `etsy` adds `generate_markdown` and `generate_pdf`.
- `video` adds mock-only `tts_generate`, `generate_images`,
  `generate_video`, `generate_subtitles`, `generate_shorts`, and
  `generate_metadata`.
- `all` runs both the video and Etsy product extensions.

The pipeline loads typed config from dataclass defaults, `core/config/app.yaml`,
optional `core/config/app.local.yaml`, and `data/<topic>/config.yaml`.

`--mock` always uses the deterministic mock provider. A non-mock text run is a
REAL run and requires `script.generation.provider: local_http`. REAL `video` and
`all` runs are rejected during readiness checks while real media adapters remain
unimplemented.

Partial runs are inclusive. `--from-step generate_outline --until-step
assemble_script` runs `generate_outline`, `generate_scenes`,
`generate_scene_scripts`, and `assemble_script`, using the same step registry as
normal execution and `run --plan`.

## Runtime State

User/runtime files are intentionally separate from source code:

```text
data/<topic>/          Topic input package
data/<topic>/prompts/  Optional active prompt templates
data/<topic>/prompts/revisions/
                       Revision snapshots for active prompt templates
data/<topic>/editable_artifacts/
                       Optional draft/approved editable artifact state
data/<topic>/editable_artifacts/<artifact_key>/revisions/
                       Revision snapshots for editable text artifacts
output/<topic>/        Generated artifacts and run results
output/.jobs/          Persistent UI command job records and captured logs
output/.ui_inputs/     Controlled browser-editor input files for CLI imports
backups/ or chosen dir  Optional topic package backups
exports/ or chosen dir  Optional publish/export package directories
topics.yaml            Topic registry
data/queue.yaml        Queue file
output/<topic>/.locks.json
```

Common text outputs:

- `facts.yaml`
- `outline.json`
- `scenes.json`
- `scene_scripts.json`
- `script.txt`
- `script_validation.json`
- `claims.json`
- `script_fact_report.json`
- `text_generation/`
- `pipeline_result.json`

Etsy outputs:

- `script.md`
- `script.pdf`
- `script.pdf.json`

Mock video/media outputs:

- `audio.mp3`
- `audio.json`
- `images/`
- `images/image.json`
- `video.mp4`
- `video.json`
- `subtitles.srt`
- `subtitles.json`
- `shorts/`
- `shorts/shorts.json`
- `metadata.json`

## UI

The browser UI is a local standard-library HTTP server. It does not call pipeline
functions directly; it builds validated CLI subprocess commands.

Run:

```powershell
python -m ui.app --host 127.0.0.1 --port 8765
```

Current browser UI scope:

- Load and select topics.
- Create topics.
- Run list/status/health/config commands.
- Show artifact tree, current artifact inventory, stale artifacts, and quality
  reports through the State tab.
- Import editable artifact drafts from relative files, approve drafts, compare
  approved content to legacy output, publish approved content, show revision
  history, and restore a selected revision through the State tab.
- Save editable artifact draft text and prompt template text directly from
  browser textareas; the backend stores controlled runtime inputs under
  `output/.ui_inputs/` and calls the same CLI import commands. Prompt templates
  can also be imported from or exported to workspace-relative files.
- Validate active prompt templates, compare them against the built-in prompt
  builders, and manage active template files through the State tab.
- Export, back up, import, and restore topic packages through the Topic tab.
- Check publish readiness and build publish/export package directories through
  the Topic tab. The Topic tab summary lists required/optional deliverables,
  missing required reasons, publish handoff tasks, and the YouTube thumbnail
  policy. It can also attach a thumbnail image before checking readiness.
- View and validate effective topic config through the State tab.
- Set a known config leaf key through the State tab without manually editing
  YAML.
- Show the downstream regeneration plan after publishing an approved artifact,
  then plan and run that rebuild through the State tab using safe mock
  execution.
- Record each UI command as a persistent job with captured stdout/stderr and a
  `job_id` in the logs panel.
- Inspect recorded jobs from the Jobs tab with list, status, logs, follow logs,
  cancel, and retry actions. Terminal jobs can be retried from the Jobs tab
  after confirmation; destructive delete/clean commands are not replayed.
- Run maintenance actions from the Maint tab: show locks, lock/unlock steps or
  artifacts, clean outputs, and run mock update/update-file workflows.
- Manage the topic queue from the Maint tab and run queued topics in mock mode.
- Run environment doctor and inspect the active topic from the Topic tab.
- Run dry-run, mock run, and auto-resume mock run, optionally bounded by From
  step and Until step selectors loaded from the backend contract.
- Delete a topic through the explicit safe delete command.
- Show command output, return code, duration, stdout, and stderr.

The UI is a local admin surface, not yet a full product UI. Keep it bound to
`127.0.0.1`; POST command requests with a browser `Origin` header are rejected
when the origin does not match the request host.

## Testing

Run the full test suite:

```powershell
pytest
```

Run the text smoke workflow:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/smoke.ps1
```

The smoke script recreates a disposable topic, activates a disposable outline
prompt template, verifies that the rendered prompt affects the next mock
generation, creates a portable topic backup package, imports/approves/restores/
publishes an edited final-script artifact, previews and runs downstream
regeneration, builds text and YouTube export packages with manifests and publish
checklists, and checks artifact/quality state commands. It writes runtime state
under `data/`, `output/`, and `topics.yaml`,
writes smoke backups under `output/.smoke_backups/`, writes smoke exports under
`output/.smoke_exports/`, and checks the job ledger CLI with `job list`. Do not
run it against important local runtime data without choosing a disposable topic
id.

## Architecture Notes

The main implementation map is in:

- `docs/PROJECT_MAP.md`
- `docs/RUNTIME_STATE.md`
- `docs/CODE_DECISIONS.md`

Read `docs/CODE_DECISIONS.md` first when you want to understand which files own
which behavior and why the current design choices were made.

## Development Roadmap

Next productization work should focus on:

1. Add in-browser rich text/JSON editors, stale dependency reasons, and richer
   regeneration scopes.
2. Add prompt template versioning, diff history, import/export bundles, and a
   browser prompt editor on top of the active-template generation hook.
3. Make approved editable artifacts the direct source for downstream steps,
   reducing reliance on legacy publish mirrors.
4. Rebuild the browser UI around the user workflow: topic, outline, scenes,
   scripts, final script, quality, export.
5. Extend the job ledger into a full background job UI with server-sent log
   streaming and richer recovery after server restart.
6. Add UI controls for topic package export/import/restore once the local
   workflow needs non-terminal backup management.
7. Add real media adapters only after the text/editing workflow is stable.
