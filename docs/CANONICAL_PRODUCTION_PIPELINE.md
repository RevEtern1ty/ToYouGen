# Canonical Production Pipeline

Updated: 2026-08-01
Decision status: Accepted
Implementation commits: `7ad79c3`, `d1dd756`, `99c0407`

## Decision

The browser application graph is the single production graph for ToYouGen.
`TopicWorkspaceService`, generation and quality jobs, Audio, Visuals,
`RenderWorkflowService`, export readiness, and `FirstVideoExportService` own
production semantics. HTTP and CLI code are adapters; they must not recreate
readiness, generation, render, or export decisions.

The older `core.pipeline` engine remains a compatibility and batch surface for
text/Etsy work during the transition. Its mock-only `video` and `all` products
are deprecated. They do not qualify the real Audio, Visuals, Render, or Deliver
workflow and must not be used as production evidence.

## Versioned Application Commands

`ProductionCommand` schema 1 binds a command name, topic ID, JSON payload, and
deterministic command ID. `ProductionCommandService` is the common dispatcher
for these command families:

- project production snapshot;
- outline, scene-plan, scene, scene-script, and final-script generation;
- validation, fact check, and content-quality analysis;
- render workspace, plan, start, cancel, and log;
- export readiness, list, create, and inspect.

`ui/backend/production_handler.py` translates HTTP actions into these commands.
The generation/quality CLI handlers use the same service. The explicit batch
surface is:

```powershell
python -m cli.main production inspect <topic>
python -m cli.main production readiness <topic>
python -m cli.main production render-plan <topic> --request-json '{}'
python -m cli.main production export <topic> --export-id <id>
```

The browser exposes the same snapshot through:

```text
GET /api/topics/<topic>/production
```

Responses identify `browser_application_v1` as the application graph. CLI and
HTTP adapters return the command result payload rather than wrapping or
reinterpreting it. A deterministic contract fixture proves identical snapshot
state and identical export manifest data through both adapters.

## Effective Specifications

`EffectiveProjectSpec` schema 1 is the validated, secret-free, canonical JSON
snapshot of all effective generation configuration for a topic. Its SHA-256 is
stable for the same effective values and changes when any value changes.
Generation jobs persist this complete snapshot in job metadata.

`EffectiveRenderSpec` schema 1 binds the exact normalized `RenderRequest`, the
project-spec SHA-256, and `video.max_duration_sec`. Render plans include the
spec in their fingerprint, so the plan ID and plan SHA-256 change with any
effective setting. Render manifests persist both the full project spec and the
render spec. The Render workspace and production snapshot expose the same
values used by the job.

Spec checksums are validated before a plan or manifest is accepted. Specs never
contain operator secrets. Missing `config.yaml` uses the validated default
configuration only for isolated compatibility/test callers; valid production
projects always have a persisted config.

## API Handler Boundary

Production actions no longer live in the large `WorkspaceApi._execute` branch
chain. `ProductionHandler` owns generation, quality, render, and export action
translation and delegates all behavior to the command service. Other feature
slices remain candidates for later handler extraction, but they cannot import
the legacy pipeline or Tk layers.

Automated dependency rules parse imports in the canonical application, handler,
and workspace modules and reject dependencies on `core.pipeline`, `ui.core`,
`ui.views`, or `ui.widgets`.

## Legacy Media and Tk Deprecation

The removal window is not before 2026-12-01 and version 1.2.0. Both conditions
must be satisfied, and removal still requires a separate compatibility review.

| Surface | Current behavior | Replacement |
|---|---|---|
| `core.pipeline --product video/all` | Mock compatibility run; emits a structured deprecation notice | Browser Audio, Visuals, Render, Deliver; `cli.main production` for supported batch inspection/delivery |
| `ui.views.main_window` Tk UI | Continues to launch and prints a deprecation notice | `python -m ui.app` |
| `ui/core` and `ui/widgets` | Retained for Tk compatibility only | Browser routes and frontend |
| `/api/command` and `/api/run` | Retained compatibility endpoints; not used by the current frontend | Typed workspace and production routes |

The Tk surface can create/list/delete projects, run Doctor, inspect status and
configuration, start legacy mock/dry runs, and invoke maintenance commands. The
browser replaces daily project, generation, quality, media, render, export,
backup, recovery, settings, and Doctor workflows. Advanced clean/lock/update
operations remain available through `python -m cli.main` during the transition.
No capability requires the Tk window as its only access path.

## Dynamic-Use Audit

Zero static imports were not treated as deletion authority. Candidate modules
were checked against Python imports, registry callables, scripts, entry points,
documentation, tests, and the active browser/Tk graphs.

| Candidate | Classification | Evidence / action |
|---|---|---|
| `core.infrastructure.external.openai_client` | REMOVE | No import, registry, script, or entry-point use; the real provider stack is under `text_generation/providers`; removed in `99c0407` |
| `core.application.common.progress` | REMOVE | No runtime or test use; job progress is persisted by `GenerationJobService`; removed in `99c0407` |
| `core.application.topic.topic_reader` | REMOVE | No runtime or test use; config/context access has canonical services; removed in `99c0407` |
| `ui.backend.topics_reader` | KEEP | Imported by `ui.backend.routes` for the compatibility topics endpoint |
| legacy `generate_images`, TTS, video, shorts adapters | DEPRECATE | Statically registered by `core.pipeline.registry.step_registry`; retained until the legacy media removal gate |
| `ui.core`, `ui.views`, `ui.widgets` | DEPRECATE | Form a reachable Tk graph; retained until the announced window and parity review |
| video/FFmpeg exception bodies using `pass` | KEEP | Exception type declarations used by active render error handling, not no-op implementations |
| browser command builder/runner | DOCUMENT | Used only by compatibility endpoints; current frontend uses typed workspace routes |

`tests/test_dead_code_inventory.py` protects both sides of the decision: removed
candidates must stay absent, while registry and compatibility candidates must
remain until their separate removal gates pass.

## Verification

- CLI/HTTP deterministic snapshot equivalence: passed.
- CLI/HTTP export-manifest equivalence: passed.
- Effective project/render spec determinism and hash-change regressions: passed.
- Generation job, render plan, render manifest, and UI spec persistence: passed.
- Canonical dependency-boundary tests: passed.
- Legacy media/Tk deprecation policy tests: passed.
- Dynamic-use removal/retention tests: passed.
- Targeted canonical and impacted workflow suite: 107 passed.
- Complete offline suite: 635 passed, 3 skipped in 38.85 seconds.
- No paid provider request was sent.

## Migration and Rollback

Existing CLI generation, validation, and fact-check command names remain valid;
their adapter now delegates to the canonical command service. Automation using
legacy mock `video/all` continues to run during the window but must migrate to
the browser workflow or supported `production` commands before removal.

Existing jobs and render artifacts remain readable. New job metadata and render
plans/manifests add effective-spec fields; older readers may ignore unknown
fields but cannot claim the new equivalence guarantee. Before rollback, stop
active jobs and preserve a rehearsed backup. Removed unused modules had no
supported entry point and have no migration data.
