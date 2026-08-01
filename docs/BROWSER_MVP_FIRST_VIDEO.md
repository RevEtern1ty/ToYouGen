# Browser MVP And First-Video Export

The ToYouGen browser workspace is a local, single-operator application over the
existing versioned artifact foundation. It provides the complete editorial path
from project context to a portable first-video production package without
replacing the CLI or creating a second source of truth.

## Start The Workspace

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m ui.app --host 127.0.0.1 --port 8765
```

Then open `http://127.0.0.1:8765/`.

The server binds to loopback by default. The MVP has no authentication, so it
must not be exposed to an untrusted network.

## Editorial Workflow

1. Create or open a project.
2. Edit and save `context.txt`.
3. Review the active outline, scene-plan, and scene-script prompt templates.
4. Preview prompt rendering with explicit variable values.
5. Generate, edit, inspect history for, and approve the outline.
6. Generate the scene plan, edit/reorder scenes, and approve scenes.
7. Generate scene scripts individually or generate only missing scripts.
8. Edit and approve each scene script.
9. Assemble a final script from approved, non-stale scene scripts.
10. Keep the current final draft, create a draft from the generated assembly,
    or explicitly replace the draft. Assembly never silently discards edits.
11. Edit, approve, validate, and fact-check the final script.
12. Generate, import, validate, listen to, and approve scene narration in
    **Audio**, then build the final audio manifest.
13. In **Visuals**, generate or edit scene prompts, generate or import each
    required primary visual, approve coverage, and build the visual manifest.
14. Generate or import, validate, and approve a 16:9 thumbnail.
15. Import optional background music and save YouTube metadata.
16. In **Render**, preview the revision-bound plan, configure motion,
    transitions, music, and subtitles, then start and validate the local MP4.
17. Review publish readiness and create an immutable export package.

Every editor warns before navigation or reload when it has unsaved changes.
The last project and view are stored in browser local storage. The primary
navigation follows the backend-derived Project, Research, Write, Review,
Produce, Render, and Deliver stages. Advanced screens are disclosed only for
the selected stage. Persisted jobs are refreshed every 1.5 seconds while work
is active, every 15 seconds while visible and idle, and every 60 seconds while
hidden. Network failures back off to a 60-second maximum, and the workspace
refreshes immediately after terminal job transitions and relevant user actions.

## Screens

- **Projects**: create, open, inspect status, and exact-confirm delete.
- **Context**: edit the source document with live document metrics.
- **Prompts**: choose a stage, edit topic overrides, inspect schemas, preview
  rendered prompts, compare revisions, restore, or reset to repository defaults.
- **Outline**: structured and raw JSON editing, generation, approval, and
  revision history.
- **Scenes**: select, edit, add, soft-delete, reorder, regenerate, and approve
  scenes individually or together.
- **Scene Scripts**: select a scene, generate, edit narration with live metrics,
  inspect versions, and approve.
- **Final Script**: edit and search text, assemble, compare versions, restore,
  and approve.
- **Quality**: run validation and fact-check jobs and inspect stale/report state.
- **Audio**: configure a voice, edit pronunciation, generate or import scene
  narration, inspect diagnostics and cost, approve revisions, and build timing.
- **Visuals**: version scene prompts, generate locally or import images/videos,
  assign four stable slot types, inspect validation and heuristic consistency,
  approve primary coverage, manage a thumbnail, and build the visual manifest.
- **Render**: preview deterministic timing, assemble approved media with local
  FFmpeg, cancel or resume jobs, inspect logs and validation, preview the current
  MP4, open SRT output, and inspect video history.
- **History**: inspect any managed artifact, compare revisions, and restore one
  as a new draft.
- **Jobs**: inspect progress and persisted logs or request cancellation.
- **Export**: inspect readiness, manage manual assets and metadata, create
  packages, and inspect manifests.
- **Settings**: inspect the effective non-secret generation configuration.

Stage labels, blockers, and next actions come from the versioned backend
workflow snapshot. See [Workflow UX Contract](WORKFLOW_UX_CONTRACT.md) for the
state evidence, first-run flow, refresh budget, and accessibility contract.

## Application Boundaries

The frontend is a dependency-free ES-module application:

```text
ui/frontend/index.html   application shell and dialogs
ui/frontend/app.js       controller, actions, polling, and dirty-state behavior
ui/frontend/api.js       JSON and binary HTTP client
ui/frontend/state.js     navigation and local browser state
ui/frontend/views.js     screen renderers
ui/frontend/styles.css   responsive operational UI
```

`ui/backend/workspace_api.py` maps typed HTTP routes to application services.
Browser edits do not call `cli.main`, construct shell commands, or spawn CLI
subprocesses.

The main application services are:

```text
core/application/projects/   project, context, config, and safe deletion
core/application/prompts/    topic prompt editing, preview, history, and reset
core/application/workspace/  versioned text artifact editing and approval
core/application/jobs/       persisted generation and quality jobs
core/application/assets/     validated manual media attachment
core/application/rendering/  plan, subtitles, persistent jobs, and revisions
core/application/export/     readiness and deterministic package assembly
```

The existing stores under `output/<topic>/text_factory/` remain authoritative.

## Write And Approval Semantics

Text and prompt writes require the content SHA-256 observed by the browser.
When another write has changed the content, the API returns:

```json
{
  "error": {
    "code": "ARTIFACT_CONFLICT",
    "message": "artifact changed since it was loaded",
    "details": {}
  }
}
```

The UI preserves the editor and its unsaved value after an error. A save creates
or updates a draft; it does not approve content. Approval is explicit and
upstream approval changes continue to mark dependent artifacts stale according
to the existing dependency graph.

Final assembly creates an immutable generated revision from approved,
non-stale scene scripts in active scene order. An existing final-script draft
is preserved until the operator selects an explicit assembly outcome.

## HTTP API Groups

The browser uses local routes in these groups:

```text
/api/projects
/api/jobs
/api/topics/{topic}/workspace
/api/topics/{topic}/context
/api/topics/{topic}/provider-settings
/api/topics/{topic}/prompts
/api/topics/{topic}/outline
/api/topics/{topic}/scenes
/api/topics/{topic}/scene-scripts
/api/topics/{topic}/final-script
/api/topics/{topic}/artifacts
/api/topics/{topic}/regenerate
/api/topics/{topic}/generate
/api/topics/{topic}/validate
/api/topics/{topic}/fact-check
/api/topics/{topic}/assets
/api/topics/{topic}/render
/api/topics/{topic}/export
/api/topics/{topic}/exports
```

JSON requests are limited to 1 MiB and reject unknown fields. Binary imports
use `application/octet-stream`; the HTTP layer has a 500 MiB hard ceiling and
the asset service applies the smaller type-specific limit. Errors are
structured and tracebacks are not sent to the browser.

## Manual Asset Safety

Assets are stored below:

```text
output/<topic>/text_factory/manual_assets/
```

The service validates the topic, kind, scene requirement, basename, extension,
size, non-empty content, and a format signature or parseable subtitle payload.
Resolved paths must remain under the topic asset root. The service records an
asset ID, original and stored names, SHA-256, byte size, media metadata, and
import time in an atomically written `index.json`.

| Kind | Extensions | Limit | Scene required |
| --- | --- | ---: | --- |
| `scene_image` | PNG, JPEG, WebP | 50 MiB | yes |
| `scene_video` | MP4, MOV, WebM | 500 MiB | yes |
| `thumbnail` | PNG, JPEG, WebP | 50 MiB | no |
| `scene_audio` | WAV, MP3, M4A, AAC, FLAC | 200 MiB | yes |
| `final_voiceover` | WAV, MP3, M4A, AAC, FLAC | 500 MiB | no |
| `background_music` | WAV, MP3, M4A, AAC, FLAC | 500 MiB | no |
| `subtitle` | SRT, VTT | 5 MiB | no |

Duplicate original names for the same kind and target are rejected. WAV imports
also record duration, channels, and sample rate. Image and audio formats are
signature-checked; subtitle text is decoded and structurally validated.

## Publish Readiness

Readiness has three aggregate states:

- `NOT_READY`: at least one required check is missing.
- `READY_WITH_WARNINGS`: required checks pass but optional production inputs
  or quality reports are missing.
- `READY`: all checks pass.

The two required checks are an approved final script and absence of recognized
placeholder markers. Validation, fact-check, audio attachment, audio
readability, known audio duration, per-scene visual coverage, matching validated
render, timed subtitles, title, description, tags, thumbnail, and local sources
are reported separately.
Quality reports only pass when they match the currently approved final-script
revision and are not stale.

An export can be created in `READY` or `READY_WITH_WARNINGS` state so an editor
can receive a useful package before every optional production asset exists.
`NOT_READY` blocks package creation. The manifest preserves the exact readiness
result and missing optional items. Readiness and package content are both
calculated from approved revisions; a newer draft remains untouched and cannot
silently change the package.

## Export Package

Packages are atomically published to:

```text
exports/<topic>/<export_id>/
```

The package layout is:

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
  # or subtitle_segments.json plus subtitles_template.srt
  final.srt                 # when a matching validated render exists
video/                      # when a matching validated render exists
  final_video.mp4
  render_manifest.json
  media_validation.json
metadata/
  youtube_metadata.json
  sources.json
  credits.txt
project/
  topic.json
  effective_config.json
  approved_revisions.json
```

The manifest records the schema, export/topic IDs, timestamp, approved artifact
revision IDs, SHA-256 hashes for packaged files, active prompt revision IDs,
provider/model provenance, included files, quality status, missing optional
assets, the optional rendered-video revision binding, and the complete
readiness snapshot. `manifest.json` is written last
after the package file list and hashes are known, so it is intentionally not
self-hashed.

If an SRT asset exists it is copied. VTT is normalized to SRT. Without a timed
subtitle asset, the exporter builds explicit subtitle segments and an editable
SRT template from approved scene scripts.

When a current media-validated render matches the approved final-script
revision, the exporter copies the exact MP4, its render manifest and validation
report, and its revision-bound `final.srt`. A stale, failed, corrupt, or missing
render remains a readiness warning and is never packaged. See
[Local Video Rendering](VIDEO_RENDERING.md).

## Project Deletion

Deletion requires a confirmation string exactly equal to the topic ID. It is
rejected while a persisted job for the topic is active. Only safe,
non-symlinked directories resolved beneath `data/`, `output/`, and `exports/`
are removed, followed by the registry entry.

## Current Limitations

- Local single-operator use only; no authentication, authorization, TLS, or
  multi-user conflict resolution beyond content hashes.
- Polling is used instead of WebSockets.
- Large binary uploads are read into memory before validation.
- Asset import validates safe container signatures and readability, not full
  media decoding, transcoding, loudness, dimensions, or codec compatibility.
- Rendering requires a local FFmpeg/ffprobe build with H.264 and AAC support.
- Export packages are immutable by export ID and currently have no delete UI.
- Scene deletion is soft at the artifact level; there is no dedicated undelete
  control yet.
- Prompt stages are limited to outline, scene plan, and scene script.
