# Step 9 Browser MVP And First-Video Export Handoff

## Executive Status

Step 9 is implemented on:

```text
Branch: Development-step-9-mvp-ui-export
Base:   33073c9 Development-step-8-selective-regeneration
```

The branch provides a complete local browser workflow from project creation to
an approved, traceable first-video production package. The browser editor calls
typed application services through the local HTTP API. It does not launch CLI
subprocesses for editorial writes.

At handoff:

- the full test suite passes;
- targeted browser/export E2E tests pass;
- Python compilation and JavaScript syntax checks pass;
- desktop and mobile-responsive browser checks pass;
- the working tree is clean;
- runtime test projects and temporary test directories have been removed;
- the branch is committed locally but is not pushed or merged.

No reproducible application bug is known in the implemented Step 9 scope.
Residual limitations are documented below and must not be represented as
production-ready automatic media generation.

## Implemented User Workflow

The browser now supports this operator path:

```text
Create project
-> edit context
-> edit prompt
-> preview prompt
-> generate outline
-> edit and approve outline
-> generate scenes from the approved outline
-> edit, reorder, add, remove, regenerate, and approve scenes
-> generate one or all missing scene scripts
-> edit and approve scene scripts
-> assemble final script
-> preserve or explicitly replace an existing final draft
-> edit and approve final script
-> validate and fact-check the approved revision
-> attach audio, visuals, subtitle, and thumbnail
-> save YouTube and music metadata
-> review publish readiness
-> export an immutable first-video package
-> continue voiceover/image work and edit in DaVinci Resolve
```

Normal editorial work does not require PowerShell or direct JSON/YAML editing.

## Browser Screens

The following views are implemented:

1. Projects and project creation.
2. Context editor.
3. Prompt editor with stage selection, schema, preview, history, compare,
   restore, and reset.
4. Structured/raw outline editor with save, approval, regeneration, and history.
5. Scene list/editor with stable IDs, add, soft-delete, reorder, regeneration,
   approval, fact references, visual direction, and duration.
6. Scene-script editor with per-scene generation, live counts, history,
   restore, save, and approval.
7. Final-script editor with assembly choices, search, live counts, history,
   restore, save, approval, and export navigation.
8. Revision-bound validation and fact-check viewer.
9. Generic artifact history, content view, compare, and restore.
10. Persisted jobs and logs with operation, target, status, stage, progress,
    start time, duration, retries, error, result revisions, and cancellation.
11. Export readiness, asset import, metadata, package list, and manifest view.
12. Non-secret provider settings summary.

The UI has dirty-navigation and `beforeunload` protection. API errors are shown
without replacing the editor DOM, so unsaved text remains available after
network, conflict, validation, or generation failures.

## Architecture

### Project And Context Application Service

`core/application/projects/project_service.py` provides:

- enriched project summaries;
- stale registry detection when a project data directory is missing;
- direct project creation;
- context reads and compare-and-swap saves;
- effective provider/config summaries without secrets;
- topic document reads for export;
- exact-confirm project deletion;
- active-job deletion guard;
- root-contained deletion of project `data`, `output`, and `exports`.

The topic initializer and registry accept injected paths. Existing defaults and
legacy callers remain compatible.

### Prompt Workspace Service

`core/application/prompts/workspace_service.py` provides:

- supported prompt-stage listing;
- active template reads;
- content-hash guarded topic revision saves;
- unsaved in-memory prompt preview;
- revision history and compare;
- restore to a selected revision;
- reset to repository default.

Preview rendering does not persist a template revision. Prompt secrets and
provider credentials are never returned.

### Versioned Workspace Integration

Existing artifact stores remain authoritative below:

```text
output/<topic>/text_factory/artifacts/
```

The Step 9 API uses the existing workspace editors for drafts, approvals,
history, compare, restore, scene identity, stale dependency state, quality
binding, and final assembly. `ArtifactSummaryDTO.active_target_id` exposes the
generated revision that can be explicitly approved before a draft exists.

### Generation Jobs

Scene-plan generation was added to selective regeneration and persisted jobs.
It:

- requires an approved outline;
- resolves the active scene-plan prompt revision;
- records a new immutable scene-plan revision;
- records immutable individual scene revisions;
- preserves drafts and approval pointers;
- records input revisions and provider/model provenance;
- supports persisted queue replay after restart.

Generation and quality operations use the existing persistent job store. The
browser polls once per second and reloads workspace state on new terminal jobs.

### Manual Assets

`core/application/assets/manual_asset_service.py` stores assets under:

```text
output/<topic>/text_factory/manual_assets/
```

Supported kinds:

| Kind | Extensions | Maximum |
| --- | --- | ---: |
| `scene_image` | PNG, JPEG, WebP | 50 MiB |
| `thumbnail` | PNG, JPEG, WebP | 50 MiB |
| `scene_audio` | WAV, MP3, M4A, AAC, FLAC | 200 MiB |
| `final_voiceover` | WAV, MP3, M4A, AAC, FLAC | 500 MiB |
| `subtitle` | SRT, VTT | 5 MiB |

The service validates topic and active scene existence, kind, scene requirement,
basename, extension, non-empty content, size, duplicate target/name, root
containment, and basic media signature/readability. WAV duration, channel count,
and sample rate are recorded. Metadata and file records are atomically saved in
`index.json`.

The HTTP upload is raw `application/octet-stream` with a 500 MiB hard ceiling.
The service then applies the smaller kind-specific limit.

### Export Service

`core/application/export/first_video_export_service.py` computes readiness and
atomically publishes immutable packages under:

```text
exports/<topic>/<export_id>/
```

Readiness and package content use approved final-script and scene-plan
revisions, even when a newer draft exists. This is explicitly covered by E2E:
the newer draft survives, while exported `final_script.txt` contains the
approved text.

`NOT_READY` blocks export. `READY_WITH_WARNINGS` and `READY` permit export.
Required checks are:

- approved final script;
- approved final script has no recognized placeholders.

Additional checks report:

- validation and fact-check bound to the approved revision;
- audio attachment, readability, and known duration;
- visual coverage for each approved active scene;
- timed subtitles;
- title, description, tags, thumbnail, and sources.

The package always contains:

```text
manifest.json
script/
  final_script.txt
  final_script.md
  scenes.json
  scene_scripts/<scene_id>.txt
  scene_scripts/<scene_id>.json
prompts/
  active_prompt_revisions.json
  rendered_prompts/
quality/
  validation_report.json
  fact_check_report.json
audio/
  README.txt
  imported/
visuals/
  README.txt
  imported/
  scene_manifest.json
subtitles/
  subtitles.srt
  # or subtitle_segments.json and subtitles_template.srt
metadata/
  youtube_metadata.json
  sources.json
  credits.txt
project/
  topic.json
  effective_config.json
  approved_revisions.json
```

The manifest includes approved revision IDs, file SHA-256 hashes, active prompt
revision IDs, provider/model provenance, included files, quality states,
readiness, and missing optional inputs. It is written last and is intentionally
not self-hashed.

### HTTP Boundary

`ui/backend/workspace_api.py` contains typed routes for:

- projects and context;
- prompts;
- workspace artifacts, revisions, compare, restore, and approvals;
- outline, scenes, scene scripts, and final script;
- generation, assembly, validation, and fact-check jobs;
- jobs, logs, and cancellation;
- assets and binary content;
- metadata, readiness, exports, and manifests;
- provider settings.

JSON writes require `application/json`, UTF-8, explicit `Content-Length`, and a
body no larger than 1 MiB. DTOs and route handlers reject unknown fields.
Expected errors are structured as `400`, `404`, `405`, `409`, `413`, or `415`.
Unhandled tracebacks are not returned to the browser.

The old `/api/command` and `/api/run` operational routes remain for backward
compatibility, but the new browser editor does not use them.

## Frontend Structure

```text
ui/frontend/index.html
  Application shell, project dialog, assembly-choice dialog, and toast region.

ui/frontend/api.js
  JSON requests, raw asset uploads, structured API/network/malformed-response
  errors.

ui/frontend/state.js
  Navigation definitions, current workspace state, dirty guard, status helpers,
  counters, and localStorage persistence.

ui/frontend/views.js
  All operational screen renderers.

ui/frontend/app.js
  Controller, actions, polling, reload behavior, generation, approval, history,
  assets, metadata, export, and error handling.

ui/frontend/styles.css
  Dense responsive application styling for desktop and narrow screens.

ui/frontend/text-factory-mark.png
  Product mark used as the first-viewport brand signal.
```

The frontend remains dependency-free vanilla JavaScript. No build system or
large framework was added.

## Data And Safety Guarantees

- Text and prompt saves use content-hash compare-and-swap.
- A stale write returns `ARTIFACT_CONFLICT` with HTTP `409`.
- Save and approval remain separate operations.
- Generation creates immutable revisions and does not overwrite drafts.
- Final assembly preserves a current draft and presents three explicit choices.
- Export is bound to approved artifacts, not draft-first UI state.
- Manual asset paths remain under the topic asset root.
- Scene-specific imports require an active scene.
- Project deletion requires exact topic-ID confirmation and rejects active jobs.
- Export publication and structured metadata writes are atomic.
- Provider settings do not expose secrets.
- The local server binds to `127.0.0.1` by default.
- Runtime `exports/` is ignored by Git.

## Test Coverage And Results

Primary E2E:

```text
tests/test_browser_mvp_export.py
```

It uses isolated temporary `data`, `output`, `exports`, registry, stores,
services, HTTP server, and job state. The complete workflow verifies:

1. project creation and workspace load;
2. context save and stale conflict;
3. prompt edit and unsaved preview;
4. mock outline job;
5. outline edit and approval;
6. scene-plan generation;
7. scene edit and reorder;
8. individual script generation;
9. script edit and approval;
10. remaining script generation;
11. final assembly;
12. final draft survival after reassembly;
13. final approval, validation, and fact-check;
14. invalid path and inactive-scene asset rejection;
15. visuals, WAV, thumbnail, and subtitle imports;
16. metadata and detailed readiness;
17. `NOT_READY` export rejection;
18. approved-only export while a newer draft survives;
19. exact package files and manifest provenance;
20. application-state persistence after reload.

Final verification commands and results:

```powershell
node --check ui/frontend/app.js
node --check ui/frontend/views.js
python -m compileall -q core ui
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.all9verified
```

Result:

```text
462 passed in 22.51s
```

The targeted browser/export and UI contract set also passed:

```text
12 passed
```

`ruff` is not installed in the project virtual environment, so no Ruff result
is claimed and no dependency was added solely for this task.

## Browser Verification

The application was inspected in the Codex in-app browser:

- desktop viewport: 1280 by 720;
- narrow viewport: 390 by 844;
- project list, context, prompt, export, navigation, badges, editors, and forms;
- mobile navigation is horizontally scrollable;
- project rail is hidden at the narrow breakpoint;
- page scroll width remained below the viewport width;
- browser console reported no errors or warnings during the narrow export check.

A disposable `visual_check` project was created through the UI and deleted
through the exact-confirm project API. Its `data`, `output`, and `exports`
roots no longer exist and the registry content was restored.

The local registry still contains pre-existing `text_mvp` and `123` entries
whose project data directories are absent in this worktree. The final UI marks
these entries with `Project data directory is missing.`, disables Open, and
leaves exact-confirm Delete available. An incomplete remembered project is not
auto-opened; its stale localStorage selection is cleared. The entries were not
removed because they are user/runtime state outside the disposable test scope.

## Commit History

The Step 9 commits covered by this handoff, in order, are:

```text
e799373 feat(workspace): add direct project and prompt services
116dafd feat(generation): add scene plan generation jobs
a477d2c feat(export): package safe first-video production assets
b38200c feat(api): expose browser workspace operations
32f4d7b feat(ui): build first-video browser workspace
dfd07d7 test(mvp): cover complete browser export workflow
4741c7c docs(mvp): document browser first-video workflow
0c09c68 fix(ui): show complete persisted job details
f2e4c57 fix(export): expose audio readiness details
3afe4bc fix(export): bind readiness to approved artifacts
cad9705 fix(ui): flag incomplete registry projects
82a17cf docs(mvp): add Step 9 implementation handoff
686a556 fix(ui): skip incomplete remembered projects
```

## Files Changed

Thirty-one source, test, documentation, and frontend asset files changed
relative to `33073c9`, including this handoff. The main groups are:

```text
core/application/assets/
core/application/export/
core/application/projects/
core/application/prompts/workspace_service.py
core/application/generation/selective_regeneration_service.py
core/application/jobs/generation_job_application.py
core/application/topic/topic_initializer.py
core/application/workspace/
core/infrastructure/storage/topic_registry.py
ui/app.py
ui/backend/routes.py
ui/backend/workspace_api.py
ui/frontend/
tests/test_browser_mvp_export.py
tests/test_ui_app.py
README.md
docs/BROWSER_MVP_FIRST_VIDEO.md
docs/RUNTIME_STATE.md
.gitignore
```

Use `git diff 33073c9..HEAD --name-status` for the exact list.

## Known Limitations

1. This is a local single-user application with no authentication, TLS, remote
   authorization, or collaborative merge model.
2. Job updates use polling rather than WebSockets.
3. Cancellation is cooperative and cannot interrupt an already executing
   external provider call until control returns.
4. Binary uploads are read into memory before service-level validation.
5. Signature/readability checks do not replace full decode, codec, loudness,
   dimensions, or production-media validation.
6. Only WAV currently provides duration metadata without another media parser.
7. Export packages prepare production inputs; they do not render final audio or
   a video container.
8. There is no automatic ElevenLabs, image-provider, DaVinci, or YouTube
   integration.
9. Export packages are immutable by ID and have no delete control in the UI.
10. Scene removal is soft in artifact history and has no dedicated undelete UI.
11. Prompt editing is limited to outline, scene plan, and scene script stages.
12. The local HTTP server is appropriate for loopback use, not deployment to an
    untrusted network.

## Recommended Next Step

The next product increment should consume this branch as a stable browser and
export foundation rather than rebuilding its services. The most useful next
work is a controlled release-integration pass:

1. review the Step 9 commits;
2. run the full suite from a clean checkout;
3. perform one real-provider text workflow with non-secret local configuration;
4. inspect the resulting package in DaVinci Resolve;
5. add media-specific validation only from observed production failures;
6. merge through the repository's normal integration process.

Do not begin automatic video rendering before the real exported package has
been used for at least one complete manual production.

## Continuation Prompt

Use this prompt in another Codex window:

```text
Continue ToYouGen from branch Development-step-9-mvp-ui-export.

Read docs/STEP9_HANDOFF.md and docs/BROWSER_MVP_FIRST_VIDEO.md first. Do not
rebuild the browser workspace or export services. Verify:

  git status --short --branch
  git log --oneline 33073c9..HEAD
  .\.venv\Scripts\python.exe -m pytest -q --basetemp=.next-verify

The Step 9 baseline has a typed direct-service browser API, versioned prompt
and artifact editing, persistent generation/quality jobs, safe manual assets,
approved-only readiness, and atomic first-video export packages.

Your next task is a release-integration and real first-package validation pass:
inspect the existing implementation, preserve all draft/approval invariants,
use no CLI subprocesses for editor operations, keep runtime data out of Git,
report any reproducible issue before changing architecture, add focused tests
for every fix, and commit changes in small file-level commits without
git add . or git add -A.

All explanations to the user must be in Russian. Code, tests, comments,
documentation filenames, branch names, and commit messages must be in English.
```
