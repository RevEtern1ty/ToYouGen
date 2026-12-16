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

The browser application graph is the production contract. Production CLI and
HTTP adapters share schema-versioned commands from `core/application/production`.
The older pipeline CLI and Tk command builders remain compatibility surfaces
with an announced removal window for mock-only media and Tk.

### `core/pipeline/`

This folder owns the pipeline engine and pipeline contracts.

- `pipeline.py` orchestrates a run: loads config, discovers existing artifacts,
  resolves resume behavior, builds steps, skips already-complete steps, enforces
  required artifacts, applies retry/timeout wrappers, records step results, saves
  `pipeline_result.json`, and updates topic status.
- `registry/step_registry.py` defines `StepDefinition` and the product-specific
  step sequences for `text`, `video`, `etsy`, and `all`. `text` is the default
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
- `artifacts/` owns immutable revisions, compare-and-swap drafts, explicit
  approval pointers, history/restore operations, legacy resolution, and
  compatibility materialization. See `docs/ARTIFACT_REVISIONS.md`.
- `generation/` provides approval-aware selective regeneration and final
  assembly without changing drafts or approvals.
- `quality/` creates validation and fact-check reports bound to exact artifact
  revisions and hashes.
- `jobs/` persists generation job state, progress, errors, retries, partial
  revision results, and cooperative cancellation.
- `workspace/` provides the backend-first editable text workspace query model,
  draft editors, stable scene identity, approval operations, history/compare,
  and final-script assembly. See `docs/TEXT_WORKSPACE.md`.
- `audio/` owns immutable scene narration revisions, approval pointers,
  pronunciation data, validation, and the final timing manifest.
- `visuals/` owns structured visual prompt revisions, immutable image/video and
  thumbnail revisions, scene-slot coverage, validation, approval, and export
  manifests. See `docs/VISUAL_PIPELINE.md`.
- `rendering/` builds deterministic revision-bound scene plans, generates SRT,
  runs persistent render jobs, publishes only validated video revisions, and
  exposes history/content to the browser and exporter. See
  `docs/VIDEO_RENDERING.md`.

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
- `artifacts/` defines schema-versioned text revision, draft, approval,
  provenance, identity, source, status, and integrity contracts.
- `generation_job.py` defines the persistent local job state machine.
- `quality.py` defines immutable, hash-bound validation and fact-check reports.
- `audio.py`, `visuals.py`, and `rendering.py` define schema-versioned
  production-media, render-plan, job, manifest, subtitle, video-revision, and
  validation contracts independent of provider and filesystem implementations.

### `core/production/`

This folder contains concrete pipeline step implementations.

- `content/` validates topic input, creates `facts.yaml`, and generates
  versioned outline, scene plan, scene, scene script, and final script records.
  Legacy JSON and `script.txt` files remain compatibility mirrors.
- `assets/` contains legacy pipeline audio/image steps.
- `audio/` and `visuals/` contain provider and media-processing adapters for the
  browser production workspaces. Visual generation includes offline mock and
  opt-in loopback local HTTP implementations.
- `video/` contains the shell-free FFmpeg runner, deterministic scene/final
  assembly engine, and ffprobe plus EBU R128 media validator used by the browser
  Render workspace.
- `products/video/` creates video, shorts, and metadata outputs.
- `products/etsy/` creates Markdown and PDF outputs.

Most external generation adapters are placeholders today. Browser video
assembly is a real local operation over operator-approved inputs and requires
FFmpeg plus ffprobe; it does not call an external generation provider.

### `core/service/`

This folder contains CLI/UI-facing query and utility services:

- `status_service.py` builds structured topic status from discovered artifacts.
- `health_pipeline.py` lives under `core/application/`, but is consumed like a
  status/diagnostic command by the CLI.
- `queue_service.py` manages `data/queue.yaml`.
- `inspect_service.py` prints a plan/config inspection for an existing output.
- `config_service.py` returns and flattens the effective config.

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
      `generate_images`, `generate_video`, `generate_shorts`,
      `generate_metadata`
    - `etsy`: `validate_topic`, `fact_check`, `generate_outline`,
      `generate_scenes`, `generate_scene_scripts`, `assemble_script`,
      `validate_script`, `fact_check_script`, `generate_markdown`,
      `generate_pdf`
    - `all`: base steps, asset steps, video steps, then Etsy steps
13. `--resume-from <step>` trims the list so execution starts at that step.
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
- `health <topic>`
- `inspect <topic>`
- `config <topic>`
- `doctor`

Topic initialization stages a complete source package before swapping it into
`data/<topic>/`. Registry or file-write failures restore the previous package;
`topics.yaml` updates use an atomic temp-file replacement.

Run commands:

- `run <topic> [--mock] [--fail-fast|--no-fail-fast] [--dry-run] [--resume-from <step|auto>] [--product text|etsy|video|all]`
- `run --cluster <cluster> [--mock] [--fail-fast|--no-fail-fast] [--dry-run] [--resume-from <step|auto>] [--product text|etsy|video|all]`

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

Maintenance commands:

- `clean <topic> --step <step>`
- `clean <topic> --all`
- `update <topic> --step <step> [--mock] [--fail-fast|--no-fail-fast]`
- `update-file <topic> --file <artifact> [--mock]`

Selective text commands:

- `regenerate outline <topic> [--prompt-revision <id>] [--mock]`
- `regenerate scene <topic> --scene <id> [--prompt-revision <id>] [--mock]`
- `regenerate scene-script <topic> --scene <id> [--prompt-revision <id>] [--mock]`
- `assemble <topic>`
- `validate-artifact <topic> --artifact-kind <kind> --artifact-id <id> --revision <id>`
- `fact-check-artifact <topic> --artifact-kind <kind> --artifact-id <id> --revision <id>`
- `jobs list [--topic <topic>]`
- `jobs status <job_id>`
- `jobs cancel <job_id>`

See `docs/SELECTIVE_REGENERATION.md` for the artifact dependency model and
cooperative cancellation boundary.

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
- Generated files live in `output/<topic>/`.
- The local runtime topic registry is `topics.yaml`. It is ignored by Git,
  starts logically empty when absent, and is created atomically with the first
  project. `topics.example.yaml` is the tracked empty template.
- The queue is `data/queue.yaml`.
- Topic locks are `output/<topic>/.locks.json`.
- Pipeline run summaries are saved to `output/<topic>/pipeline_result.json`.
- Versioned artifact quality reports are stored below each artifact's
  `quality/` directory.
- Persistent local jobs and logs are stored under `output/.jobs/`.

Common generated artifacts include:

- `facts.yaml`
- `script.txt`
- `audio.mp3`
- `audio.json`
- `images/`
- `video.mp4`
- `shorts/`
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

Versioned templates for `outline`, `scene_plan`, and `scene_script` are managed
by `core/application/prompts/`. Built-in wording lives under
`core/config/prompts/defaults/`; selected global revisions live under
`data/.prompt_templates/`, and topic overrides live under
`data/<topic>/prompts/`. Exact system, user, and combined prompts are persisted
under `output/<topic>/text_factory/prompts/rendered/` before provider
invocation. See `docs/PROMPT_MANAGEMENT.md`.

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
shorts and publishing metadata revalidate the current video pair before discovery.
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

`ui/backend/workspace_api.py` serves typed project and operator services.
`ui/backend/production_handler.py` translates generation, quality, render, and
export actions into the same `ProductionCommandService` used by the production
CLI. The browser never imports `core.pipeline` or the Tk packages.

`ui/core`, `ui/views`, and `ui/widgets` form the deprecated Tk graph. They keep
building CLI subprocess commands only for compatibility. `/api/command` and
`/api/run` are also compatibility endpoints and are not called by the current
frontend. See `docs/CANONICAL_PRODUCTION_PIPELINE.md`.

### Real Generation Adapters

Real generation is intentionally bounded:

- Structured text supports deterministic mock and configured local HTTP
  providers, with prompts and raw responses persisted for diagnostics.
  The canonical provider API lives under
  `core/production/content/text_generation/providers/`; the older single-script
  provider stack has been removed.
- A loopback integration test exercises the complete `REAL` text pipeline over
  actual HTTP and verifies provider envelopes. This proves the adapter contract,
  not external endpoint availability or generated-content quality.
- The legacy pipeline TTS, image, video, and shorts real modes raise
  `GenerationError` before writing incomplete artifacts. The production browser
  uses the separate Audio, Visuals, and Render application services.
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
