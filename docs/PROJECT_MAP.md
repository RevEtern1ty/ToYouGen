# ToYouGen Project Map

This document describes the current backend architecture as it exists in the
repository. It is a map of current behavior, not a redesign proposal.

## High-Level Folder Map

```text
ToYouGen/
  cli/                         Argparse command surface for local operations.
  core/
    application/               Use-case orchestration around topics, config,
                                pipeline maintenance, retry, timeout, progress.
    config/                    Global app config files and app config loader.
    domain/                    Domain-level data structures and pure helpers.
    infrastructure/            Filesystem, YAML, logging, storage, external stubs.
    pipeline/                  Pipeline engine, step registry, artifacts,
                                dependency helpers, planning, result model.
    production/                Concrete generation step implementations.
    service/                   Read/query services used by CLI and UI commands.
  data/                        Topic source folders and queue file.
  output/                      Generated topic outputs, locks, and run results.
  exceptions/                  Project-specific exception types.
  tests/                       Backend, CLI, and UI regression tests.
  ui/                          Local browser and Tk UI wrappers around the CLI.
```

## Important Backend Folders

### `cli/`

`cli/main.py` is the main command entry point. It parses commands, delegates to
core services and application operations, translates pipeline success into exit
codes, and prints logs through `core.infrastructure.logging.logger.log`.

The CLI is also the integration contract for both UI surfaces. The Tk and
browser backends build `python -m cli.main ...` subprocess commands instead of
importing pipeline functions directly.

### `core/pipeline/`

This folder owns the pipeline engine and pipeline contracts.

- `pipeline.py` orchestrates a run: loads config, discovers existing artifacts,
  resolves resume behavior, builds steps, skips already-complete steps, enforces
  required artifacts, applies retry/timeout wrappers, records step results, saves
  `pipeline_result.json`, and updates topic status.
- `registry/step_registry.py` defines `StepDefinition` and the product-specific
  step sequences for `text`, `video`, `etsy`, and `all`. Step implementations
  are lazy-loaded when executed, so registry/contract reads do not import every
  generation adapter. `text` is the default
  MVP boundary and stops after the validated, offline-checked script. The local
  matcher reports conservative numeric/date contradictions only when strongly
  overlapping evidence names the same subject; it never claims internet
  verification. Report status is derived from coverage, contradictions,
  warnings, and errors; health/status expose the verdict counts and limitations.
  `claims.json` and `script_fact_report.json` are published as one rollback-safe
  file group. TTS uses the same contract for `audio.mp3` and `audio.json`; both
  outputs are required before the registry marks the step complete.
- `result.py` defines `StepResult` and `PipelineResult`.
- `planning/plan.py` turns an existing `script.txt` plus generation config into
  an estimated scene/image/runtime plan.
- `core/service/run_plan_service.py` builds the non-mutating CLI run plan used
  by `run <topic> --plan`. It validates config/readiness/provenance and reports
  whether each step would run, skip existing complete outputs, or block on
  missing requirements without writing output or topic status. It shares the
  same inclusive `--from-step`/`--until-step` selection semantics as execution.
- `core/service/artifact_service.py` exposes the current artifact contract for
  CLI/UI use. It can print the product step tree, topic artifact inventory, and
  stale/incomplete artifact report.
- `core/service/editable_artifact_service.py` is the first explicit bridge
  between editable user state and legacy pipeline files. It supports draft and
  approved imports, approval, diff, and publish for `outline_path`,
  `scenes_path`, `scene_scripts_path`, and `script_path`, plus revision history
  and restore into draft/approved state.
- `core/service/regeneration_service.py` plans and executes downstream-only
  rebuilds after a changed artifact is published.
- `core/service/quality_service.py` summarizes the current quality state for
  `script.txt`, `script_validation.json`, and `script_fact_report.json`.
- `artifacts/` defines known artifact keys, discovery rules, and artifact-to-step
  mappings.
- `dependencies/` contains dependency helpers used by update/invalidation flows.

### `core/application/`

This folder contains use-case level operations that coordinate domain,
pipeline, and infrastructure modules without being the low-level pipeline engine.

- `topic/` initializes, validates, and locks topics.
- `delete/` provides the guarded explicit delete operations.
- `pipeline_operation/` handles clean, update, health, cluster run, and
  auto-resume operations.
- `config/` loads the effective `GenerationConfig`.
- `common/` contains shared operational helpers such as retry, timeout, and
  progress.

### `core/infrastructure/`

This folder provides adapters for filesystem, YAML, logging, storage paths,
topic registry persistence, lock persistence, and external-provider stubs.

Important storage paths currently come from `core/infrastructure/storage/paths.py`:

- `DATA_DIR`: `data/`
- `OUTPUT_DIR`: `output/`
- `TOPICS_FILE`: `topics.yaml`

`core/infrastructure/storage/topic_registry.py` persists the topic registry in
`topics.yaml`. `lock_store.py` persists topic locks in
`output/<topic>/.locks.json`. `yaml_loader.py` is the shared YAML loader.

### `core/domain/`

This folder contains backend concepts that are not tied to storage or command
execution:

- `statuses.py` defines allowed topic statuses.
- `script_parser.py` extracts scenes from script files.
- `config/generation_config.py` defines the typed generation config dataclasses
  and validation rules.

### `core/production/`

This folder contains concrete pipeline step implementations.

- `content/` validates topic input, creates `facts.yaml`, and generates
  `script.txt`.
- `assets/` creates audio and images.
- `products/video/` creates video, subtitles, shorts, and metadata outputs.
- `products/etsy/` creates Markdown and PDF outputs.

Most real generation adapters are placeholders today. Mock mode is the supported
safe execution path for local runs.

### `core/service/`

This folder contains CLI/UI-facing query and utility services:

- `status_service.py` builds structured topic status from discovered artifacts.
- `health_pipeline.py` lives under `core/application/`, but is consumed like a
  status/diagnostic command by the CLI.
- `queue_service.py` manages `data/queue.yaml`.
- `job_service.py` manages persistent UI command job records under
  `output/.jobs/`, including captured stdout/stderr logs and cancel requests.
- `topic_package_service.py` exports/imports portable topic ZIP packages with
  `data/<topic>/`, optional `output/<topic>/`, a manifest, zip-slip protection,
  and rollback around registry updates.
- `export_package_service.py` inspects final publish/export readiness and builds
  package directories with profile-specific required deliverables, summary
  counts, an `export_manifest.json`, and a `PUBLISH_CHECKLIST.md` handoff file.
- `inspect_service.py` prints a plan/config inspection for an existing output.
- `config_service.py` returns and flattens the effective config.
- `config validate <topic> --json` returns a machine-readable config gate for
  UI/CI, and `config set <topic> <key> <value>` safely updates topic config
  leaf values, while `config <topic>` remains the human-readable flat view.
- `prompt_template_service.py` manages active topic prompt templates, validates
  template variables, renders active templates for generation, and exposes
  CLI-friendly validation/diff/import/export/history/restore helpers.

## Current Pipeline Flow

1. A CLI command calls `core.pipeline.pipeline.run(topic, ...)`. The topic id is
   validated before any data, output, config, or lock path is constructed.
2. A `PipelineResult` is created with mode `MOCK` or `REAL`; its explicit
   `outcome` distinguishes completed, failed, dry-run, topic-locked, and
   nothing-to-resume results.
3. The pipeline checks `output/<topic>/.locks.json`; a topic lock skips the run.
4. The generation config is loaded from dataclass defaults, `core/config/app.yaml`,
   optional `core/config/app.local.yaml`, and `data/<topic>/config.yaml`.
   YAML/schema failures are surfaced as controlled `ValidationError` failures.
5. Pipeline preflight resolves the actual text provider. `MOCK` always uses the
   deterministic provider; `REAL` rejects `provider: mock`. Real `video` and
   `all` runs are rejected while their asset adapters remain mock-only. The
   resolved provider is persisted as `text_provider` in `pipeline_result.json`.
6. A mutating REAL initial run requires registry status `approved` or `ready`.
   REAL resume/update also accepts `error` and `done`; mock and dry runs bypass
   this editorial gate. The accepted status is saved as
   `topic_status_at_start` in the result.
7. Unless this is a dry run, the topic status in `topics.yaml` is set to
   `processing`.
8. Existing artifacts are discovered from `output/<topic>/` and merged into the
   pipeline artifact store only when the previous run provenance matches the
   current topic inputs, effective config, mode, product, and text provider.
   Missing or stale provenance forces a full rebuild; dry runs may still read
   existing artifacts to calculate a non-mutating plan.
9. Stale artifact paths are removed from the in-memory artifact store.
10. If `script.txt` already exists, the pipeline builds a plan with scene count,
   image count, and estimated runtime.
11. If `--resume-from auto` is used, health analysis chooses the first step with
   status `missing`, `partial`, or `blocked`.
12. The product registry builds the step list:
    - `text`: `validate_topic`, `fact_check`, `generate_outline`,
      `generate_scenes`, `generate_scene_scripts`, `assemble_script`,
      `validate_script`, `fact_check_script`
    - `video`: `validate_topic`, `fact_check`, `generate_outline`,
      `generate_scenes`, `generate_scene_scripts`, `assemble_script`,
      `validate_script`, `fact_check_script`, `tts_generate`,
      `generate_images`, `generate_video`, `generate_subtitles`,
      `generate_shorts`, `generate_metadata`
    - `etsy`: `validate_topic`, `fact_check`, `generate_outline`,
      `generate_scenes`, `generate_scene_scripts`, `assemble_script`,
      `validate_script`, `fact_check_script`, `generate_markdown`,
      `generate_pdf`
    - `all`: base steps, asset steps, video steps, then Etsy steps
13. `--resume-from <step>` and its UI-facing alias `--from-step <step>` trim
    the list so execution starts at that step. `--until-step <step>` trims the
    list after that inclusive end step. Invalid ranges are rejected before any
    step executes.
14. A dry run stops before executing steps and only prints available plan data.
15. Each step is processed in order:
    - step locks mark the step as successful with message `locked`
    - already-existing declared outputs cause a `skipped` result
    - required artifacts are validated before execution
    - the step function is called with only the supported keyword arguments from
      its signature
    - retry and timeout wrappers are applied
    - declared outputs are validated and merged into the artifact store
16. After all steps, `output/<topic>/pipeline_result.json` is saved.
17. Topic status becomes `done` if every recorded step succeeded, otherwise
   `error`.

The effective fail-fast value comes from `pipeline.fail_fast` unless the CLI
uses `--fail-fast` or `--no-fail-fast`. A fail-fast exception still persists the
partial result and sets topic status to `error`. With fail-fast disabled, missing
requirements are recorded as controlled step failures and independent later
steps may continue.

## Current Important CLI Commands

All commands are run from the repository root as:

```powershell
python -m cli.main <command>
```

Topic commands:

- `list`
- `init <topic> [--title <title>] [--status <status>] [--niche <niche>] [--cluster <cluster>] [--episode <number>] [--overwrite]`
- `delete topic <topic> --yes`
- `status <topic>`
- `set-status <topic> <draft|suggested|approved|ready|processing|done|error>`
- `topic export <topic> --file <path.zip> [--include-output] [--json]`
- `topic backup <topic> [--dir backups] [--include-output] [--json]`
- `topic import --file <path.zip> [--topic <new_topic>] [--yes] [--json]`
- `topic restore --file <path.zip> [--topic <topic>] [--yes] [--json]`
- `health <topic>`
- `inspect <topic>`
- `config <topic>`
- `config get <topic> [--json]`
- `config validate <topic> [--json]`
- `config set <topic> <dot.key> <yaml-scalar-value> [--json]`
- `doctor`
- `doctor --json`
- `doctor --json --strict`
- `job list [--json] [--limit <n>]`
- `job status <job_id> [--json]`
- `job logs <job_id> [--stream all|stdout|stderr] [--tail <lines>] [--json]`
- `job cancel <job_id> [--json]`
- `job retry <job_id> [--yes] [--json]`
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

Topic initialization stages a complete source package before swapping it into
`data/<topic>/`. Registry or file-write failures restore the previous package;
`topics.yaml` updates use an atomic temp-file replacement.

Topic package commands use ZIP files with `manifest.json`, `data/<topic>/...`,
and optional `output/<topic>/...`. Import can rename the topic id and rewrites
the imported `topic.yaml` id field. Existing data/output targets are rejected
unless `--yes` is passed, and registry failures roll data/output changes back.
Archive members are validated before extraction so absolute paths, `..`, drive
letters, and backslash paths are rejected.

Publish/export package commands write directories rather than topic ZIP files.
`export readiness` performs the same profile checks without writing a package.
The `text` profile requires the final script and quality artifacts; the
`youtube` profile also requires video, metadata, and subtitles. Subtitles are a
first-class `subtitles_path` artifact (`subtitles.srt` plus `subtitles.json`),
so package readiness can report stale or incomplete subtitle outputs instead of
checking only for a loose file. Readiness and package reports include summary
counts for required and optional deliverables plus publish handoff tasks. YouTube
handoff includes `thumbnail_path` when an operator has attached it with
`artifact thumbnail`; otherwise it documents the remaining manual thumbnail
step. The manifest and `PUBLISH_CHECKLIST.md` are always written by `export
package`, and `--allow-missing` lets operators inspect an incomplete package
report without treating the command as a failure.

Run commands:

- `run <topic> [--mock] [--fail-fast|--no-fail-fast] [--dry-run] [--resume-from <step|auto>] [--from-step <step>] [--until-step <step>] [--product text|etsy|video|all]`
- `run <topic> --plan [--mock] [--fail-fast|--no-fail-fast] [--resume-from <step|auto>] [--from-step <step>] [--until-step <step>] [--product text|etsy|video|all]`
- `run --cluster <cluster> [--mock] [--fail-fast|--no-fail-fast] [--dry-run] [--resume-from <step|auto>] [--from-step <step>] [--until-step <step>] [--product text|etsy|video|all]`

`run --plan` is intentionally single-topic and non-mutating. It uses the same
step registry, config loader, readiness checks, lifecycle gate, provenance
fingerprint, artifact discovery contracts, and inclusive step-range validation
as a real run, then prints a human-readable step plan. It returns `2` if the
requested range would start from a step whose required artifacts are
unavailable.

`config get` exposes the merged effective config as text or JSON.
`config validate` returns a structured `{ok, config, errors}` report and exits
with `2` on invalid topic config.
`config set` is intentionally limited to known leaf keys from the effective
config. It writes only `data/<topic>/config.yaml`, parses the new value as a YAML
scalar, validates the merged effective config after writing, and restores the
previous file on failure.

`artifact tree` is the product contract view. `artifact current` reads
`output/<topic>/`, validates each known artifact, and compares the last run
fingerprint to the current topic inputs/config/execution identity. `artifact
stale` narrows that report to stale or incomplete outputs and returns `2` when
they exist. `quality report` is the JSON-friendly quality gate for the final
script and returns `2` when required quality artifacts are missing, stale, or
failed; `--strict` also fails warning-level fact-check reports.

`artifact import/approve/diff/publish` supports `outline_path`, `scenes_path`,
`scene_scripts_path`, and `script_path`. Draft/approved copies live under
`data/<topic>/editable_artifacts/<artifact_key>/`. Publishing is explicit and
atomic: approved or draft content is validated, then written to the legacy
`output/<topic>/` artifact. Structured JSON publishes also update the matching
`text_generation/*_selected.json` mirror so discovery keeps treating the
top-level compatibility file as complete. Existing downstream outputs are
expected to become stale until their producer steps run again.
Each import, approval, publish, and restore creates a revision snapshot under
`data/<topic>/editable_artifacts/<artifact_key>/revisions/`. `artifact history`
lists these snapshots and `artifact restore` copies a selected revision back to
draft or approved state after validation.

`regenerate downstream` is the explicit follow-up to a changed or published
artifact. `--plan --json` reports the producer, first downstream step,
clean/rebuild scope, and CLI command tails without importing provider/config-
heavy execution modules. `artifact publish --product <product>` embeds the same
downstream plan in its publish report so CLI and UI users can see the next
safe rebuild scope immediately after publishing. Execution validates the current
artifact, preflights the producing step, cleans only downstream step outputs,
and resumes from the first downstream step. It does not clean or rerun the
artifact's producer, so a published edit remains the source being validated or
consumed.

`prompt activate` and `prompt import` validate a plain-text template and publish
it as `data/<topic>/prompts/<purpose>.txt`. The next generation run renders that
active template instead of the built-in prompt builder for `outline`,
`scene_plan`, or `scene_script`. Because templates live under `data/<topic>`,
they are user input and participate in provenance/freshness through the existing
topic-source fingerprint.
Prompt imports also create revision snapshots under
`data/<topic>/prompts/revisions/<purpose>/`; `prompt history` lists them and
`prompt restore` validates a selected revision before making it active again.

Cluster execution is ordered by episode, records a result for each topic, and
continues after controlled topic failures. The command returns `2` if the
cluster is empty or any topic fails; unexpected exceptions still propagate.

Queue commands:

- `queue add <topic>`
- `queue list`
- `queue run`
- `queue clear`

`queue run` peeks at the head and removes it only after a successful, non-empty
pipeline result. A failed, rejected, or topic-locked run stays at the head.

Job commands:

- `job list [--json] [--limit <n>]`
- `job status <job_id> [--json]`
- `job logs <job_id> [--stream all|stdout|stderr] [--tail <lines>] [--json]`
- `job cancel <job_id> [--json]`
- `job retry <job_id> [--yes] [--json]`

The browser UI records each subprocess command as a job under `output/.jobs/`.
The job record stores command metadata, pid when available, status, return code,
duration, and captured stdout/stderr. `job cancel` is best-effort: it records a
cancel request and attempts to terminate a still-running pid. This gives the
project recovery-visible job history without changing the pipeline execution
model into a full scheduler yet.

Maintenance commands:

- `clean <topic> --step <step>`
- `clean <topic> --all`
- `update <topic> --step <step> [--mock] [--fail-fast|--no-fail-fast]`
- `update-file <topic> --file <artifact> [--mock]`

Before `update` or `update-file` removes any output, a non-mutating preflight
validates the topic id, product/step membership, REAL lifecycle status, complete
topic input package, effective config, and provider/product readiness. Any
rejection leaves existing artifacts untouched.

Lock commands:

- `lock <topic> --step <step>`
- `unlock <topic> --step <step>`
- `lock <topic> --artifact <artifact>`
- `unlock <topic> --artifact <artifact>`
- `locks <topic>`

## Backend Storage Contracts

- Topic source data lives in `data/<topic>/`.
- Optional active prompt templates live in `data/<topic>/prompts/`.
- Prompt template revision snapshots live in
  `data/<topic>/prompts/revisions/<purpose>/`.
- Editable draft/approved artifact state lives in
  `data/<topic>/editable_artifacts/<artifact_key>/`.
- Editable revision snapshots live in
  `data/<topic>/editable_artifacts/<artifact_key>/revisions/`.
- Generated files live in `output/<topic>/`.
- The global topic registry is `topics.yaml`.
- The queue is `data/queue.yaml`.
- Topic locks are `output/<topic>/.locks.json`.
- Pipeline run summaries are saved to `output/<topic>/pipeline_result.json`.
- UI command job records are saved under `output/.jobs/<job_id>/`.
- Browser editor input files are saved under `output/.ui_inputs/` before the UI
  calls CLI import commands.
- Topic package backups are ZIP files wherever the user chooses, commonly
  `backups/` or a local runtime directory under `output/`.
- Publish/export package directories are written wherever the user chooses
  inside the workspace, commonly under `output/exports/`.

Common generated artifacts include:

- `facts.yaml`
- `script.txt`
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

## Known Fragile Areas

### Config System

The typed config expects top-level keys such as `script`, `tts`, `images`,
`video`, `shorts`, `metadata`, and `pipeline`. Topic initialization emits this
shape. Externally supplied legacy configs with top-level `generation`, `output`,
`content`, or `text` keys fail validation with a migration-oriented error.

Pipeline execution, resume planning, health, status, inspect, and config output
all load topic overrides from `data/<topic>/config.yaml`. The output directory
contains generated artifacts only and is never treated as a config source.
`core/application/config/generation_config_loader.py` is the sole merge loader;
the obsolete repository-root `config.yaml` and duplicate
`core/config/app_config_loader.py` have been removed.

### Artifacts

Artifact keys, physical filenames, producer steps, discovery rules, update
mapping, and clean/delete targets are centralized in
`core/pipeline/artifacts/artifacts.py`.

Structured text generation stores prompts, candidate JSON, selected JSON, and
raw provider responses under `output/<topic>/text_generation/`. Raw responses
are written before JSON parsing, so failed real-provider output can be inspected
without repeating the provider call.
Active prompt templates are read from `data/<topic>/prompts/` before generation.
If no active template exists for a purpose, generation falls back to the built-in
prompt builder and still saves the rendered prompt under
`output/<topic>/text_generation/prompts/` for auditability.

Local HTTP error bodies are also persisted before failure. Pipeline retries are
limited to transport and rate-limit/server failures; malformed JSON and
deterministic schema violations fail after the first attempt. Provider transport
timeouts remain retryable, but the process-level soft step timeout is not: its
worker cannot be forcibly stopped safely, so the pipeline records the timeout
and aborts without starting an overlapping attempt. The CLI reports this as a
controlled generation failure, and cluster execution does not advance to the
next topic after a soft timeout.

Structured validators require complete outline fields, contiguous scene order,
valid outline-section references, and an exact ordered match between scene-plan
ids and scene-script ids. Script word counts are derived from narration instead
of trusting provider-supplied counts. Structured JSON decoding is type-strict:
strings, integers, and string lists are not coerced from incompatible JSON types.
Unknown document and nested-object fields are rejected instead of being silently
discarded, making provider schema drift visible before selected publication.
Scene scripts must preserve the scene-plan id, title, order, and duration;
narration is the only generated content allowed to replace the planning shell.
`script_validation.json` and `script_fact_report.json` persist the exact
`script.txt` SHA-256 and become incomplete automatically when the script changes.
Fact-report results must also match `claims.json` by claim id, text, and order;
duplicate or structurally incomplete claims are not discoverable artifacts.
Embedded evidence records require declared source types, stable source metadata,
bounded scores, and evidence-backed checked verdicts.
Manual evidence ids include the full source filename, preventing `.md`/`.txt`
files with the same stem from colliding in fact reports.
Image collection metadata is exposed as `image_meta_path`; canonical
`metadata_path` is owned only by the video `generate_metadata` step.
`audio.json` is an exact snapshot bound to both `script.txt` and `audio.mp3`
with SHA-256 hashes, byte/character counts, mode, and an aware timestamp.
Video `metadata.json` is regenerated from the current topic/script and bound to
both `script.txt` and `video.mp4` hashes; its producer requires both artifacts.
`images/image.json` is a required exact manifest bound to the script and every
image filename, byte size, and SHA-256; extra or altered files invalidate it.
`video.mp4` and `video.json` publish atomically; the sidecar binds video bytes to
the exact audio and image manifest and is included in clean/delete targets.
Video completeness also revalidates upstream `audio.json` and `images/image.json`;
subtitles, shorts, and publishing metadata revalidate the current video pair
before discovery.
`subtitles.srt` and `subtitles.json` publish atomically; the sidecar binds the
subtitle track to the current script and video hashes.
The atomic `shorts` directory includes `shorts.json`, binding the source video
and every generated clip by filename, byte size, and SHA-256.
`script.md` is validated as the exact canonical Markdown rendering of the
current topic name and `script.txt`; stale or manually altered copies are ignored.
`script.pdf` and `script.pdf.json` publish atomically; the sidecar binds current
script/markdown inputs and PDF bytes and is included in maintenance targets.
Both mock and real `fpdf2` PDF rendering paths publish the same validated pair,
and failed sidecar publication rolls back the previous PDF pair.
Etsy markdown/PDF producers consume the `script_path` and `markdown_path`
artifacts passed by the pipeline, with canonical output paths only as fallback.
Environment doctor checks include actionable remediation hints, including the
explicit `python -m pip uninstall fpdf` fix for legacy PDF namespace conflicts.
Runtime log call sites use ASCII markers (`[RUN]`, `[OK]`, `[WARN]`, and peers),
while the logger still preserves non-marker Unicode from user content.
A repository test enforces ASCII-only Python sources under `core`, `cli`, `ui`,
and `tests`; localized/user-facing Unicode must use escapes or external data.
Claims, fact-report results, and embedded evidence use exact field sets; unknown
or missing schema fields make the artifact incomplete.
`script_validation.json` is rechecked against the current script path, hash,
text counts, validator minimum, execution mode, and timezone-aware timestamp.
`facts.yaml` uses an exact offline-only schema with unique ids and controlled
YAML failures; local extraction preserves decimal and `.?!` sentence boundaries.
Generated scene plans are also checked against `script.max_scenes`; fixed mode
requires exactly `script.fixed_scene_count` scenes in real and mock execution.
Generation config sections reject unknown nested fields and incompatible YAML
scalar types; booleans are never accepted as integer worker/count values.
The `local_http` endpoint is validated before execution and accepts only
credential-free HTTP(S) URLs with a valid host and port.
Successful provider responses are read with a fixed byte limit; oversized
payloads fail deterministically while retaining a truncated raw diagnostic.
Operational logs normalize decorative Unicode markers to stable ASCII labels,
so PowerShell captures remain readable on non-UTF-8 Windows consoles.

The selected JSON files are the authoritative downstream inputs. Top-level
`outline.json`, `scenes.json`, and `scene_scripts.json` are compatibility mirrors;
artifact discovery accepts them only when they exactly match their selected file.

Single-file pipeline artifacts are published through same-directory temporary
files and atomic replacement. A failed JSON/text/binary writer leaves the prior
complete artifact intact and removes its temporary file.

Text-provider settings have one canonical location: `script.generation`.
The removed legacy `text` section and other unknown top-level generation config
sections fail validation instead of being silently ignored.

Topic ids use a shared safe-name validator before pipeline, query, clean, lock, or delete path
construction. `validate_topic` also requires regular, non-empty `topic.yaml`,
`context.txt`, and `config.yaml` files, validates topic metadata, and rejects an
id mismatch before generation proceeds.

Query commands return exit code `2` through controlled `ValidationError` when
the topic or required query input is unavailable. `health` for a registered but
not-yet-generated topic remains a successful `init` state.

Legacy `delete <topic>` is disabled. Full deletion requires the explicit
`delete topic <topic> --yes` form; all clean/delete/lock paths are checked
against their allowed storage root before filesystem access.

`generate_images` keeps its image metadata inside the declared `images_dir`;
the directory is the pipeline artifact boundary for that step.

### Clean, Update, and Locks

Clean behavior is driven by `STEP_CLEAN_TARGETS` in
`core/application/pipeline_operation/clean_pipeline.py`. Update behavior uses
dependency helpers in `core/pipeline/dependencies/` plus artifact-to-step mapping
from `core/pipeline/artifacts/artifact_map.py`.

`regenerate downstream` uses the same product step registry and dependency graph
as update/clean operations, but derives the scope from an artifact key. This is
the safe path after `artifact publish`: the published artifact is preserved, and
only dependent outputs are removed before the run resumes.

Dependency graphs are built from `StepDefinition.depends_on`. Changes to step
names, produced artifacts, or product support must keep the registry and shared
artifact contract aligned; UI product/step choices are derived from the same
registry.

Locks are stored per topic in `.locks.json`. Topic locks skip full pipeline
execution. Step locks preserve already-complete outputs without running the
step. Artifact locks are respected by clean operations. CLI/UI artifact keys such as
`script_path` are resolved through the artifact registry and stored as physical
topic-relative paths such as `script.txt`. Invalid lock JSON/schema fails closed
instead of silently treating the topic as unlocked.

A locked step is successful only when all of its declared outputs are already
complete; otherwise the run records a controlled failure. Health step ordering
comes from the product registry, and scene planning uses structured scene counts
rather than counting non-empty lines in `script.txt`.

### UI Integration

Both UI surfaces use the CLI as their execution backend:

- `ui/core/` builds commands for the Tk desktop views.
- `ui/backend/` serves the browser frontend and runs validated CLI subprocesses.

Supported products, run steps, and artifact-producing delete steps come from the
pipeline registry. The browser reads them from `/api/contract`, so it does not
keep a separate step list in JavaScript. Run step selectors produce
`--from-step` and `--until-step` CLI args; delete selectors stay limited to
artifact-producing steps.

The browser UI also exposes JSON-backed State actions for config, artifact, and
quality visibility: config validation, artifact tree, current artifacts,
stale/incomplete artifacts, normal quality report, strict quality report, and
downstream regeneration planning. Publish reports now include the downstream
plan for the selected product, including plan/run command tails, so users do not
need to remember which follow-up command is required. The State tab can also run
downstream regeneration in mock fail-fast mode after user confirmation. These
actions still run through the CLI command builder and do not import pipeline
internals from the frontend.
The same State tab can set known config leaf keys through `config set`, avoiding
manual YAML editing for common adjustments. It can also import editable drafts
from relative files, approve drafts, diff approved content against legacy
output, publish approved content, list revision history, and restore a selected
revision to draft or approved state.
For direct textarea edits, the backend writes controlled files under
`output/.ui_inputs/` and then invokes the same `artifact import` or
`prompt import` CLI command. This keeps the CLI as the behavioral contract while
removing the need for the user to hand-create source files.
The State tab also routes `prompt validate`, `prompt diff`, `prompt import
--file`, and `prompt export --file` through the same CLI builder so active
prompt checks, built-in comparison, and template file movement stay terminal/UI
consistent.
State-tab config controls route `config get`, `config validate`, and
`config set` through the same builder so config viewing, validation, and safe
leaf updates stay terminal/UI consistent.
The Topic tab also exposes `topic export/backup/import/restore` package commands
and `export readiness`/`export package` publish workflows through the same
command builder. Its publish summary lists required and optional deliverables,
missing required reasons, publish handoff checklist tasks, the thumbnail policy,
and the generated package path, manifest, or checklist when present. The Topic
tab can attach a thumbnail image via the same CLI-backed artifact command before
readiness/package checks.
Every browser command response includes a `job_id`; stdout/stderr are captured
both in the response and in `output/.jobs/<job_id>/` for later CLI inspection.
The Jobs tab routes `job list/status/logs/cancel/retry` through the CLI command
builder, so recorded command inspection, best-effort cancellation, and confirmed
retry of terminal jobs are available without leaving the browser. Retry creates
a new job record and refuses to replay destructive delete/clean commands. Follow
logs uses the read-only `/api/job-snapshot` endpoint so polling does not create
extra job records.
The Maint tab routes `clean`, `update`, `update-file`, `lock`, `unlock`, and
`locks` through the same CLI command builder. Browser update actions force mock
execution; destructive clean actions require browser confirmation.
The same tab exposes `queue add/list/run/clear`; queue runs are forced through
mock mode. Topic tab diagnostics route `doctor` and `inspect` through CLI
commands as well.

The UI surfaces intentionally use mock and dry-run paths for generation runs and
do not enable real production API calls. Browser POST command routes also reject
mismatched `Origin` headers so another browser origin cannot directly submit
local admin commands.

### Real Generation Adapters

Real generation is intentionally bounded:

- `core/infrastructure/external/openai_client.py` currently joins facts into
  text locally.
- Structured text supports deterministic mock and configured local HTTP
  providers, with active topic prompt templates, rendered prompts, and raw
  responses persisted for diagnostics.
  The canonical provider API lives under
  `core/production/content/text_generation/providers/`; the older single-script
  provider stack has been removed.
- A loopback integration test exercises the complete `REAL` text pipeline over
  actual HTTP and verifies provider envelopes. This proves the adapter contract,
  not external endpoint availability or generated-content quality.
- TTS, image, video, and shorts real modes raise `GenerationError` before
  writing incomplete artifacts.
- Subtitles are local deterministic SRT output and do not call an external
  provider.
- PDF generation is local through `fpdf2`; mock PDF generation does not invoke
  the real renderer.

Current safe local execution should use `--mock` unless a real adapter has been
implemented and tested separately.

## Glossary

- Topic: A named unit of work, usually matching `data/<topic>/`,
  `output/<topic>/`, and an entry in `topics.yaml`.
- Artifact: A generated file or directory tracked by a pipeline artifact key,
  such as `script_path`, `audio_path`, `images_dir`, or `video_path`.
- Step: A `StepDefinition` entry with a name, function, required artifacts, and
  produced artifacts.
- Pipeline result: The in-memory `PipelineResult` for a run, saved as
  `output/<topic>/pipeline_result.json` after execution.
- Config: The typed `GenerationConfig` assembled from defaults, global config,
  optional local config, and topic config.
- Lock: A persisted guard in `output/<topic>/.locks.json` that can apply to a
  whole topic, a step, or an artifact path.
