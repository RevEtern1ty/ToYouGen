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
  tests/                       Backend, CLI, UI, and admin regression tests.
  ui/                          Local desktop UI wrapper around the CLI.
  ui_admin/                    FastAPI admin UI wrapper around the CLI.
```

## Important Backend Folders

### `cli/`

`cli/main.py` is the main command entry point. It parses commands, delegates to
core services and application operations, translates pipeline success into exit
codes, and prints logs through `core.infrastructure.logging.logger.log`.

The CLI is also the integration contract for both UI layers. The desktop UI and
admin UI build `python -m cli.main ...` subprocess commands instead of importing
pipeline functions directly.

### `core/pipeline/`

This folder owns the pipeline engine and pipeline contracts.

- `pipeline.py` orchestrates a run: loads config, discovers existing artifacts,
  resolves resume behavior, builds steps, skips already-complete steps, enforces
  required artifacts, applies retry/timeout wrappers, records step results, saves
  `pipeline_result.json`, and updates topic status.
- `registry/step_registry.py` defines `StepDefinition` and the product-specific
  step sequences for `video`, `etsy`, and `all`.
- `result.py` defines `StepResult` and `PipelineResult`.
- `planning/plan.py` turns an existing `script.txt` plus generation config into
  an estimated scene/image/runtime plan.
- `artifacts/` defines known artifact keys, discovery rules, and artifact-to-step
  mappings.
- `dependencies/` contains dependency helpers used by update/invalidation flows.

### `core/application/`

This folder contains use-case level operations that coordinate domain,
pipeline, and infrastructure modules without being the low-level pipeline engine.

- `topic/` initializes, reads, deletes, and locks topics.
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
- `products/video/` creates video, shorts, and metadata outputs.
- `products/etsy/` creates Markdown and PDF outputs.

Most real generation adapters are placeholders today. Mock mode is the supported
safe execution path for local runs.

### `core/service/`

This folder contains CLI/UI-facing query and utility services:

- `status_service.py` builds structured topic status from discovered artifacts.
- `health_pipeline.py` lives under `core/application/`, but is consumed like a
  status/diagnostic command by the CLI.
- `queue_service.py` manages `data/queue.yaml`.
- `inspect_service.py` prints a plan/config inspection for an existing output.
- `config_service.py` returns and flattens the effective config.

## Current Pipeline Flow

1. A CLI command calls `core.pipeline.pipeline.run(topic, ...)`.
2. A `PipelineResult` is created with mode `MOCK` or `REAL`.
3. The pipeline checks `output/<topic>/.locks.json`; a topic lock skips the run.
4. The generation config is loaded from dataclass defaults, `core/config/app.yaml`,
   optional `core/config/app.local.yaml`, and `data/<topic>/config.yaml`.
5. Unless this is a dry run, the topic status in `topics.yaml` is set to
   `processing`.
6. Existing artifacts are discovered from `output/<topic>/` and merged into the
   pipeline artifact store.
7. Stale artifact paths are removed from the in-memory artifact store.
8. If `script.txt` already exists, the pipeline builds a plan with scene count,
   image count, and estimated runtime.
9. If `--resume-from auto` is used, health analysis chooses the first step with
   status `missing`, `partial`, or `blocked`.
10. The product registry builds the step list:
    - `video`: `validate_topic`, `fact_check`, `generate_text`,
      `tts_generate`, `generate_images`, `generate_video`, `generate_shorts`,
      `generate_metadata`
    - `etsy`: `validate_topic`, `fact_check`, `generate_text`,
      `generate_markdown`, `generate_pdf`
    - `all`: base steps, asset steps, video steps, then Etsy steps
11. `--resume-from <step>` trims the list so execution starts at that step.
12. A dry run stops before executing steps and only prints available plan data.
13. Each step is processed in order:
    - step locks mark the step as successful with message `locked`
    - already-existing declared outputs cause a `skipped` result
    - required artifacts are validated before execution
    - the step function is called with only the supported keyword arguments from
      its signature
    - retry and timeout wrappers are applied
    - declared outputs are validated and merged into the artifact store
14. After all steps, `output/<topic>/pipeline_result.json` is saved.
15. Topic status becomes `done` if every recorded step succeeded, otherwise
   `error`.

## Current Important CLI Commands

All commands are run from the repository root as:

```powershell
python -m cli.main <command>
```

Topic commands:

- `list`
- `init <topic> [--title <title>] [--status <status>] [--niche <niche>] [--cluster <cluster>] [--episode <number>] [--overwrite]`
- `delete <topic>`
- `status <topic>`
- `health <topic>`
- `inspect <topic>`
- `config <topic>`

Run commands:

- `run <topic> [--mock] [--fail-fast] [--dry-run] [--resume-from <step|auto>] [--product video|etsy|all]`
- `run --cluster <cluster> [--mock]`

Queue commands:

- `queue add <topic>`
- `queue list`
- `queue run`
- `queue clear`

Maintenance commands:

- `clean <topic> --step <step>`
- `clean <topic> --all`
- `update <topic> --step <step> [--mock] [--fail-fast]`
- `update-file <topic> --file <artifact> [--mock]`

Lock commands:

- `lock <topic> --step <step>`
- `unlock <topic> --step <step>`
- `lock <topic> --artifact <artifact>`
- `unlock <topic> --artifact <artifact>`
- `locks <topic>`

## Backend Storage Contracts

- Topic source data lives in `data/<topic>/`.
- Generated files live in `output/<topic>/`.
- The global topic registry is `topics.yaml`.
- The queue is `data/queue.yaml`.
- Topic locks are `output/<topic>/.locks.json`.
- Pipeline run summaries are saved to `output/<topic>/pipeline_result.json`.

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

There are two config shapes in the repository. The newer typed config expects
top-level keys such as `script`, `tts`, `images`, `video`, `shorts`, `metadata`,
and `pipeline`. Older files and templates still use keys such as `generation`,
`output`, and `content`. Unknown old-style keys are ignored by
`GenerationConfig.from_dict`, so some topic config values may not affect current
pipeline behavior.

The pipeline initially loads config from `data/<topic>/`, but when an existing
`script.txt` is discovered it builds the plan after loading config from
`output/<topic>/`. That makes config source location important when resuming or
planning from existing outputs.

### Artifacts

Artifact keys and file names are defined in more than one place: step
definitions, artifact discovery, artifact maps, clean targets, and production
step return values. These mappings are not fully centralized.

There are current naming mismatches to watch:

- Etsy generation writes `script.md` and `script.pdf`, while discovery expects
  `content.md` and `output.pdf`.
- `generate_images` writes `images/image.json` and returns `metadata_path`, but
  the step only declares `images_dir` as its produced artifact.
- `EXPECTED_ARTIFACTS` only includes the core video artifacts used by status
  display, not every possible product artifact.

### Clean, Update, and Locks

Clean behavior is driven by `STEP_CLEAN_TARGETS` in
`core/application/pipeline_operation/clean_pipeline.py`. Update behavior uses
dependency helpers in `core/pipeline/dependencies/` plus artifact-to-step mapping
from `core/pipeline/artifacts/artifact_map.py`.

There are multiple dependency maps in use. Changes to step names, produced
artifacts, or product support must keep the registry, clean targets, dependency
maps, artifact maps, UI command builders, and tests aligned.

Locks are stored per topic in `.locks.json`. Topic locks skip full pipeline
execution. Step locks mark a step as successful without running it. Artifact
locks are respected by clean operations.

### UI Integration

Both UI layers use the CLI as their backend contract:

- `ui/` builds local subprocess commands for desktop UI actions.
- `ui_admin/` exposes FastAPI endpoints, stores jobs in memory, and runs CLI
  subprocesses in background threads.

The UI command builders duplicate allowed product names, step names, and safe
maintenance command lists. Any CLI command shape or step-name change needs a
matching UI update and regression test.

The UI surfaces intentionally use mock and dry-run paths for generation runs and
do not enable real production API calls.

### Real Generation Adapters

Real generation is not fully implemented:

- `core/infrastructure/external/openai_client.py` currently joins facts into
  text locally.
- TTS real mode raises `GenerationError`.
- Image real mode raises `NotImplementedError`.
- Video generation only writes a file in mock mode.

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
