# ToYouGen Code Decisions

This document explains where the important logic lives, what each area owns, and
why the current design is shaped this way. It is written for maintainers who
need to understand the project before changing it.

## Design Principles

- The CLI is the stable integration contract. UI surfaces call the CLI instead
  of importing pipeline internals.
- Runtime state lives in `data/`, `output/`, and `topics.yaml`; source code does
  not depend on committed runtime files.
- Pipeline steps declare their required and produced artifacts. The engine uses
  those declarations for validation, skipping, update, clean, and health logic.
- Mock mode is deterministic and safe for local development.
- Real mode is allowed only where an adapter has an explicit contract. Today
  that means real text through `local_http`; real media/video remain blocked.
- File publication favors atomic replacement and sidecar metadata, so incomplete
  outputs are not silently treated as complete.

## CLI Layer

Files:

- `cli/main.py`
- `cli/parser.py`
- `cli/dispatcher.py`
- `cli/commands/*.py`

Responsibilities:

- Parse user commands with `argparse`.
- Route each command to a narrow handler.
- Convert controlled project errors into stable exit codes.
- Print human-readable logs.

Decisions:

- The project keeps one CLI entry point: `python -m cli.main`.
- Browser and desktop UI use this CLI as their backend contract. This keeps UI
  code thin and prevents a second execution path from drifting away from CLI
  behavior.
- `doctor --json` prints raw JSON without timestamped log lines because CI and
  UI code need machine-readable diagnostics.
- `run --plan` is non-mutating and exists so users can see what a run would do
  before writing output or changing topic status.
- `--from-step` is a friendlier alias for the existing `--resume-from` contract,
  and `--until-step` adds an inclusive end boundary for controlled partial
  builds.

## Pipeline Engine

Files:

- `core/pipeline/pipeline.py`
- `core/pipeline/result.py`
- `core/pipeline/registry/step_registry.py`
- `core/pipeline/registry/products.py`
- `core/pipeline/readiness.py`
- `core/pipeline/provenance.py`
- `core/pipeline/planning/plan.py`
- `core/service/run_plan_service.py`
- `core/service/artifact_service.py`
- `core/service/editable_artifact_service.py`
- `core/service/quality_service.py`
- `core/service/config_service.py`
- `core/service/prompt_template_service.py`
- `core/service/regeneration_service.py`
- `core/service/job_service.py`
- `core/service/topic_package_service.py`
- `core/service/export_package_service.py`

Responsibilities:

- Build the product-specific step list.
- Load config and readiness constraints.
- Discover existing artifacts.
- Compare provenance/fingerprints.
- Skip complete steps when dependencies were not rebuilt.
- Enforce required and produced artifact contracts.
- Apply retry and timeout wrappers.
- Save `pipeline_result.json`.
- Update topic status after mutating execution.
- Expose non-mutating artifact and quality reports for UI/CI.
- Expose the first editable artifact bridge for structured text/final-script
  draft, approved, diff, revision history, restore, and explicit publish
  operations.
- Expose effective config and config validation reports for UI/CI.
- Expose active prompt template validation, diff, import, export, and rendering.
- Expose active prompt template revision history and restore.
- Plan and run downstream-only regeneration after a changed artifact is
  published.
- Persist UI command job records, logs, and cancel requests for later CLI
  inspection.
- Retry terminal UI command jobs with explicit confirmation while refusing
  destructive delete/clean replays.
- Export, import, back up, and restore portable topic packages.
- Inspect final publish/export readiness and build package directories with
  manifest-backed deliverable checks plus an operator handoff checklist.
- Attach operator-provided YouTube thumbnails as a first-class
  `thumbnail_path` artifact for publish packages.

Decisions:

- `StepDefinition` is the center of the execution contract. A step must declare
  `name`, `requires`, `produces`, and optional `depends_on`.
- Step functions are lazy-loaded from their implementation modules. This lets
  contract commands such as `artifact tree --json` work without importing every
  generation adapter up front.
- Product selection is declarative: `text` is the base pipeline, while `etsy`,
  `video`, and `all` append product-specific steps.
- Existing output is reused only when it is complete and provenance still
  matches the current inputs/config/mode/product/provider.
- `run --plan` reuses the same registry/readiness/provenance concepts, but does
  not call step functions and does not write topic status.
- Partial runs use one registry-derived step selection rule in both execution
  and planning: start is inclusive, end is inclusive, and ranges ending before
  their start are rejected.
- `artifact tree/current/stale` deliberately reads the existing legacy pipeline
  artifact registry. It is not the future draft/approval model, but it gives UI
  and users one consistent place to understand the current files.
- `editable_artifact_service.py` supports `outline_path`, `scenes_path`,
  `scene_scripts_path`, and `script_path`. Structured publishes write both the
  top-level compatibility JSON and the matching selected mirror under
  `output/<topic>/text_generation/` as one file group.
- Publishing editable artifacts is explicit and atomic. It writes legacy
  `output/<topic>/` artifacts only through `artifact publish`; downstream
  artifacts intentionally become stale until their steps run again. Publish
  reports include the selected product's downstream regeneration plan so the
  next rebuild scope is visible immediately after the edit is published.
- Editable artifact revisions are append-only snapshots under
  `data/<topic>/editable_artifacts/<artifact_key>/revisions/`. Import, approve,
  publish, and restore events all write snapshots so a previous version can be
  restored into draft or approved state without hand-copying files.
- `regenerate downstream` is intentionally artifact-first. It finds the
  artifact's producer step, cleans only downstream step outputs, and resumes from
  the first downstream step. The producer output is preserved so an approved
  manual edit is not overwritten before validation or fact checks consume it.
  The plan includes command tails for the safe plan and mock fail-fast run.
- `quality report` treats `script_validation.json` and
  `script_fact_report.json` as bound to the current `script.txt` hash. Warning
  reports pass the normal gate and fail the strict gate.
- `config get/validate` keeps old `config <topic>` behavior intact while adding
  JSON output that frontend code and CI can consume without parsing log text.
- `config set` deliberately updates only known leaf keys from the effective
  config. It parses values as YAML scalars, writes `data/<topic>/config.yaml`
  atomically, validates the resulting merged config, and restores the previous
  file if validation fails. This gives UI/CLI a safe path for common settings
  without exposing raw YAML editing.
- `prompt_template_service.py` keeps editable prompt templates in
  `data/<topic>/prompts/` rather than `output/`, because active prompts are
  source inputs for the next run and should affect provenance/freshness.
- Prompt template revisions live under `data/<topic>/prompts/revisions/` for
  the same reason: they are recoverable source state, and restore validates the
  template before it becomes active again.
- `job_service.py` stores browser command jobs in `output/.jobs/` because these
  records are runtime observability state, not topic source input and not source
  code. The ledger is intentionally process-agnostic JSON/text so
  `job list/status/logs/cancel/retry` can inspect or retry past jobs after a UI
  restart. Retry creates a new job record, requires confirmation for mutating
  commands, and refuses destructive delete/clean replays.
- `topic_package_service.py` owns ZIP packaging instead of putting that logic in
  CLI handlers. Packages include `manifest.json`, the topic source folder, and
  optional generated output. Import/restore reject unsafe archive paths before
  extraction, rewrite `topic.yaml` when cloning to a new topic id, and roll back
  data/output swaps if registry registration fails.
- `export_package_service.py` owns final handoff packaging separately from topic
  ZIP packages. Topic packages move working state between environments; export
  packages copy publishable deliverables into a manifest-backed directory and
  report missing required outputs by profile. Export packages also write
  `PUBLISH_CHECKLIST.md`; YouTube handoff copies an attached
  `thumbnail_path` artifact to `youtube/thumbnail.jpg` and falls back to a
  manual thumbnail checklist item when none is present.

## Topic Lifecycle

Files:

- `core/application/topic/topic_initializer.py`
- `core/application/topic/lifecycle.py`
- `core/application/topic/validation.py`
- `core/infrastructure/storage/topic_registry.py`
- `core/service/topic_package_service.py`
- `core/domain/statuses.py`

Responsibilities:

- Validate topic ids before path construction.
- Create `data/<topic>/topic.yaml`, `config.yaml`, and `context.txt`.
- Register topics in `topics.yaml`.
- Enforce lifecycle gates for REAL mutating runs.
- Move topic source/output packages between local environments.

Decisions:

- Mock and dry-run flows bypass editorial lifecycle gates to keep local testing
  easy.
- REAL initial runs require an approved/ready topic. REAL resume/update flows
  also allow error/done because recovery often starts from a previous run.
- Topic initialization stages files before publishing them so failed writes do
  not leave a half-created source package.
- Topic import/restore follows the same rollback idea across `data/`,
  optionally `output/`, and `topics.yaml`. Existing destinations require
  explicit `--yes` because they can replace user-authored topic state.

## Config System

Files:

- `core/domain/config/generation_config.py`
- `core/application/config/generation_config_loader.py`
- `core/service/config_service.py`
- `core/config/app.yaml`
- `core/config/app.local.example.yaml`

Responsibilities:

- Define typed config sections.
- Merge defaults, app config, optional local config, and topic config.
- Reject unsupported legacy sections and unknown fields.
- Provide flattened config output for CLI/UI.

Decisions:

- The canonical text-provider section is `script.generation`.
- Unknown config keys fail fast. This is stricter than silently ignoring fields,
  but it makes broken migrations and typos visible.
- `app.local.yaml` is optional local override state and should not be required
  for normal tests.
- Topic-level config writes go through `config set` so user-facing changes are
  validated against the same typed config model before they are accepted.

## Artifact Contracts

Files:

- `core/pipeline/artifacts/artifacts.py`
- `core/pipeline/artifacts/artifact_discovery.py`
- `core/pipeline/artifacts/validation.py`
- `core/pipeline/artifacts/artifact_map.py`
- `core/infrastructure/storage/atomic.py`
- `core/service/artifact_service.py`
- `core/service/editable_artifact_service.py`
- `core/service/regeneration_service.py`

Responsibilities:

- Define known artifact keys and physical paths.
- Validate whether files/directories are complete.
- Rediscover complete outputs between runs.
- Support clean/update/delete target mapping.
- Publish files with atomic replacement.
- Provide CLI/UI inventory and stale reports without writing runtime state.
- Store draft/approved editable text artifacts and publish them explicitly to
  legacy output.
- Store editable artifact revision snapshots and restore them into draft or
  approved state.
- Rebuild dependent outputs from an artifact key without rewriting the artifact
  itself.

Decisions:

- Sidecar files such as `audio.json`, `video.json`, `subtitles.json`,
  `images/image.json`, `shorts/shorts.json`, and `script.pdf.json` bind outputs
  to input hashes and generated bytes.
- Top-level selected text artifacts remain compatibility mirrors. The editable
  artifact layer now provides drafts, approvals, revisions, and explicit
  publish-back to those legacy files.
- `artifact current` marks complete artifacts as stale when
  `pipeline_result.json` provenance no longer matches current topic inputs,
  config, mode, product, and text provider.
- Editable state lives under `data/<topic>/editable_artifacts/` because it is
  user-authored source state, not generated output. Legacy top-level artifacts
  remain compatibility targets until downstream steps read approved artifacts
  directly.
- Revision snapshots live beside editable state, also under `data/`, because
  they are recovery source state. Restore validates content before it becomes a
  draft or approved artifact.
- Downstream regeneration currently consumes the published legacy artifact. This
  keeps the workflow explicit and compatible with existing validators while the
  deeper source-of-truth migration is still pending.

## Text Generation

Files:

- `core/production/content/text_generation/generation_service.py`
- `core/production/content/text_generation/prompt_builder.py`
- `core/service/prompt_template_service.py`
- `core/production/content/text_generation/providers/*.py`
- `core/production/content/generate_outline.py`
- `core/production/content/generate_scenes.py`
- `core/production/content/generate_scene_scripts.py`
- `core/production/content/assemble_script.py`

Responsibilities:

- Build prompts.
- Render active topic prompt templates when present.
- Call the selected text provider.
- Persist prompts, raw responses, candidates, selected JSON, and mirrors.
- Validate structured outline, scene, and scene-script documents.
- Assemble the final script.

Decisions:

- Mock text output is deterministic for repeatable tests.
- The local HTTP provider is the only current real text adapter.
- Raw responses are saved before parsing so failures can be inspected without
  repeating provider calls.
- The built-in prompt builders remain the fallback contract. Active plain-text
  templates in `data/<topic>/prompts/<purpose>.txt` override the rendered prompt
  for `outline`, `scene_plan`, and `scene_script`, so a prompt edit changes the
  next generation result path instead of being only a preview feature.
- Browser prompt editing and richer visual comparison are still future work.

## Quality and Fact Checks

Files:

- `core/production/content/validate_script.py`
- `core/production/content/fact_check.py`
- `core/production/content/fact_check_script.py`
- `core/production/content/script_fact_check/*.py`

Responsibilities:

- Extract local facts from topic context.
- Validate script structure/counts.
- Extract claims from the generated script.
- Match claims against local evidence.
- Produce `claims.json` and `script_fact_report.json`.
- Provide a CLI/UI quality gate through `core/service/quality_service.py`.

Decisions:

- Fact-checking is offline and evidence-local. It does not claim internet
  verification.
- Reports are bound to the exact script hash; stale reports are not treated as
  current.

## Product Outputs

Files:

- `core/production/products/etsy/generate_markdown.py`
- `core/production/products/etsy/generate_pdf.py`
- `core/production/assets/tts_generate.py`
- `core/production/assets/generate_images.py`
- `core/production/products/video/generate_video.py`
- `core/production/products/video/generate_subtitles.py`
- `core/production/products/video/generate_shorts.py`
- `core/production/products/video/generate_metadata.py`

Responsibilities:

- Produce optional product artifacts after the base text pipeline.

Decisions:

- Etsy Markdown/PDF output is local and usable.
- TTS, images, video, and shorts are mock-only in the current MVP.
- Subtitles are generated locally from `script.txt` as `subtitles.srt` with a
  `subtitles.json` sidecar bound to the current script and video hashes.
- REAL `video` and `all` are blocked in readiness checks instead of creating
  partial or misleading media artifacts.

## Operations

Files:

- `core/application/pipeline_operation/clean_pipeline.py`
- `core/application/pipeline_operation/update_pipeline.py`
- `core/application/pipeline_operation/health_pipeline.py`
- `core/application/pipeline_operation/auto_resume.py`
- `core/application/delete/*.py`
- `core/infrastructure/storage/lock_store.py`
- `core/service/job_service.py`

Responsibilities:

- Clean output by step or full topic.
- Rebuild changed steps and dependents.
- Report topic health.
- Resolve auto-resume.
- Delete explicit targets safely.
- Apply topic/step/artifact locks.
- Store and inspect UI command job history.

Decisions:

- Destructive operations validate topic ids, paths, product/step membership, and
  readiness before removing files.
- Legacy `delete <topic>` is disabled; full topic deletion requires
  `delete topic <topic> --yes`.
- Locks fail closed when lock JSON is invalid.
- Job cancellation is best-effort. When a running job has a pid, `job cancel`
  records the request and tries to terminate the process. Completed jobs are not
  mutated into a fake cancelled state; their real terminal status is preserved
  with a cancel message.

## UI

Files:

- `ui/app.py`
- `ui/backend/server.py`
- `ui/backend/routes.py`
- `ui/backend/contract.py`
- `ui/backend/command_builder.py`
- `ui/backend/validation.py`
- `ui/frontend/index.html`
- `ui/frontend/app.js`
- `ui/frontend/styles.css`
- `ui/views/*.py`
- `ui/core/*.py`

Responsibilities:

- Serve local browser UI.
- Validate frontend requests.
- Build CLI subprocess commands.
- Display command output and topic state.
- Display artifact and quality state summaries parsed from JSON CLI stdout.
- Record command jobs and display their `job_id`.
- Provide a small Tk desktop wrapper.

Decisions:

- UI does not import `core.pipeline.pipeline.run` directly.
- Browser UI is intentionally local/admin-only today.
- Real/prod runs stay disabled in UI until auth/origin protections and real
  adapters exist.
- Browser POST command routes reject mismatched `Origin` headers. This is a
  local CSRF guard for the admin surface, not a replacement for authentication if
  the UI is ever exposed beyond loopback.
- Most State tab actions are read-only. It calls `artifact ... --json`,
  `quality report --json`, `config validate --json`, and `regenerate downstream
  --plan --json` through the same backend command builder as other UI actions,
  then renders compact summaries while leaving raw stdout/stderr in the logs
  panel. It also calls editable artifact commands for draft import, approval,
  legacy-vs-approved diff, approved publish, revision history, and revision
  restore. Approved publish passes the selected product so its JSON report can
  render the downstream plan and exact follow-up command tails. The current
  mutating State actions are `config set`, editable import, approval, publish,
  revision restore, and downstream regeneration; the state changes that can
  overwrite workflow state ask for explicit confirmation.
- Run step selectors are populated from `/api/contract` and validated in the
  backend command builder before becoming `--from-step`/`--until-step` CLI
  arguments.
- Browser command execution uses `Popen` instead of direct in-process pipeline
  calls. Each command writes a persistent job record with args, pid, return code,
  duration, stdout, and stderr, while the HTTP response remains synchronous for
  the simple local UI.
- Browser textarea editors do not import prompt/artifact services directly.
  The backend writes user text to `output/.ui_inputs/` and then runs the same
  CLI import command used by file-based workflows.
- Browser prompt validation, diff, file import, and export actions route
  through `prompt validate`, `prompt diff`, `prompt import --file`, and
  `prompt export --file` CLI commands, so template checks, built-in comparisons,
  and template file movement stay consistent with terminal workflows.
- Browser config viewing, validation, and leaf updates route through `config
  get`, `config validate`, and `config set`, so UI config workflows keep the
  same effective-config contract as terminal use.
- Topic package controls in the browser also route through the CLI command
  builder, so backup/import/restore semantics stay identical to terminal use.
- Publish package controls in the browser also route through the CLI command
  builder, so profile checks, overwrite behavior, and missing-deliverable exit
  codes stay identical to terminal use.
- Jobs tab controls route through `job list/status/logs/cancel/retry` CLI
  commands, so browser job inspection, cancellation, and confirmed retry share
  the same persistent ledger behavior as terminal workflows. Follow logs reads
  `/api/job-snapshot` directly so polling stdout/stderr does not create nested
  job records.
- Maint tab controls route through existing clean/update/lock CLI commands.
  Browser update actions force mock mode, and destructive clean actions require
  confirmation before the command is submitted.
- Queue controls route through existing queue CLI commands. Browser queue runs
  force mock mode. Topic diagnostics route through `doctor` and `inspect` CLI
  commands so environment and topic-plan checks stay consistent with terminal
  workflows.

## Test Strategy

Files:

- `tests/`
- `scripts/smoke.ps1`

Responsibilities:

- Protect CLI contracts.
- Protect config/schema behavior.
- Protect pipeline step/artifact behavior.
- Exercise mock and local HTTP text flows.
- Verify safety rules around paths, delete, clean, locks, and runtime state.

Decisions:

- Tests avoid external production APIs.
- Smoke scripts are allowed to mutate disposable runtime state.
- Unit tests should use temp directories and monkeypatch storage roots when they
  touch `data/`, `output/`, or `topics.yaml`.
- Topic package tests cover export contents, import renaming, overwrite refusal,
  rollback on registry failure, and zip-slip rejection.
- Export package tests cover manifest/checklist publication, copied complete
  items, missing required deliverables, and YouTube thumbnail handoff policy.
- Thumbnail artifact tests cover image conversion, path safety, metadata, and
  artifact validation.
- Editable artifact tests cover revision history and restore in addition to the
  existing draft/approved/publish flow.

## Current Productization Gaps

The next major work should add:

- In-browser rich text/JSON editors, dependency-aware stale reasons, and richer
  downstream rebuild scopes.
- Richer prompt comparison UI.
- UI workflows around user tasks rather than internal endpoints.
- Generated thumbnail variants and external upload integrations.
- Live job log streaming and richer recovery.
- Real media adapters after the text/editing workflow is stable.
