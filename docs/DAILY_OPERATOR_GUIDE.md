# Daily Operator Guide

ToYouGen is designed for browser-based daily work. Project and application
settings should be changed in the UI, not by editing YAML or JSON files.

## Start a work session

1. Double-click `start_toyougen.cmd`.
2. Wait for the Projects page.
3. Check the top-bar save indicator before closing or switching projects.
4. Use **Doctor** if the application reports warnings or a project looks broken.

Starting again while ToYouGen is already running reuses the healthy local
instance instead of starting a duplicate.

The workspace groups daily work into seven stages: **Project** (context,
prompts, settings), **Research** (sources), **Write** (outline, scenes, scene
scripts, final script), **Review** (quality and history), **Produce** (audio and
visuals), **Render** (render and jobs), and **Deliver** (export). Select a stage
to reveal its detailed screens. The state, next action, and blockers come from
persisted backend evidence, so reloads and tabs do not invent completion.

## Find and manage projects

The Projects page lists recent work first and shows the current stage, status,
draft/stale counts, validation state, last job, and health.

- Search by title or topic ID.
- Filter active, archived, healthy, draft-bearing, stale, or broken projects.
- **Rename** changes the display title without changing the stable topic ID.
- **Duplicate** copies project inputs and configuration into a new topic ID. It
  intentionally starts with fresh generated state so copied identity records
  cannot refer to the source project.
- **Archive** hides a project from the active filter without deleting it.
- **Delete** requires typing the exact topic ID and moves state to recovery
  trash; it is not an immediate permanent deletion.

## Edit safely

Context, outline, scene, scene-script, and final-script editors autosave after a
short idle interval. The save indicator changes through `Unsaved`, `Saving`,
and `Saved`.

ToYouGen keeps an additional local browser buffer while an editor is dirty. If
the page is refreshed or the browser closes unexpectedly:

- a buffer based on the same server revision is reapplied and autosaved;
- a buffer based on an older revision opens a recovery choice;
- **Keep server copy** discards the local buffer;
- **Restore local copy** makes the local text visible and saves only after the
  explicit choice.

Transient network failures are retried. A revision conflict is never silently
overwritten. Approvals remain explicit and are never performed by autosave.

## Configure providers

Use top-bar **Settings** for application defaults and runtime paths. Use the
project navigation **Settings** for language, style, tone, duration, provider,
model, endpoint, timeout, retries, and temperature for one project.

Secrets are entered only in Application Settings. A saved secret is displayed
as configured, never as its original value. Leave the text provider set to
`mock` for deterministic local work without paid calls. `local_http` accepts
only a loopback endpoint. Choose `remote_http` only after reviewing the exact
HTTPS hostname shown in Settings and checking the remote-data consent box.
Changing that hostname invalidates the old consent. A legacy non-loopback
`local_http` value is visible for migration but blocked until it is changed to
`remote_http` with consent or replaced by a loopback URL.

On Windows, saved provider secrets are protected for the current user with
DPAPI. Legacy plaintext secret JSON is migrated in place without a plaintext
backup. Non-Windows portable storage is unencrypted and requires explicit risk
consent. Qualification checks never run automatically: real providers remain
`NOT_CONFIGURED` or `NOT_TESTED` until current, explicitly authorized canary
evidence exists. Treat `UNKNOWN` or `EXPIRED` pricing as having no trustworthy
cost amount; review the catalog provenance before budgeting.

FFmpeg and TTS fields configure the project **Audio** workflow. Their warnings
do not block text drafting. Mock WAV generation and manual WAV import remain
available without a paid provider; compressed normalization and AAC delivery
require FFmpeg.

Use **Visuals** only after scene scripts and the final script are approved.
Generate editable prompts, then import owned/licensed images or clips or use the
local mock generator. Approve one primary slot per active scene, review license
warnings, approve a 16:9 thumbnail, and build the visual manifest before export.
Set `TOYOUGEN_VISUAL_ENDPOINT` only for a trusted loopback image service.

Open **Render** after the audio and visual manifests are current. Confirm the
YouTube 1080p profile and FPS, choose motion and transition settings, optionally
select imported background music, and choose sidecar, embedded, or burned-in
subtitles. Preview the deterministic plan before starting. The active job can
be cancelled between FFmpeg stages and a retry reuses only checksum-verified
scene intermediates. Review every media-validation check before treating the
preview as the current production video. A valid current render is added to the
next export only while it still matches the approved final script.

See [Local Video Rendering](VIDEO_RENDERING.md) for FFmpeg configuration,
storage, resume behavior, validation limits, and export paths.

Doctor also reports conservative Windows path-budget warnings. ToYouGen keeps
its own revision and quality-report publication long-path safe, but FFmpeg or
another external tool may still need a shorter application data root.

## Back up important work

Use **Backup** on a project card before a risky edit or use top-bar **Backups**
for project and all-project backups. A backup is offered only after its file
list and SHA-256 checksums have been verified.

Restoring over an existing project is refused. Restoring to the original ID
recovers all included state when that ID is free. Restoring as a different ID
copies project inputs and configuration, adds `(copy)` to the title, and resets
generated state to keep project identity consistent.

Read [Backup and Recovery](BACKUP_AND_RECOVERY.md) before a restore.

For retention cleanup, always inspect the generated preview, pin anything that
must be preserved, and type the exact plan ID to confirm. Project data, project
history, exports, backups, and active work are protected by policy. Cleanup is
audited but deleted eligible files are not recoverable, so rehearse a current
backup first.

See [Workflow UX Contract](WORKFLOW_UX_CONTRACT.md) for stage completion
evidence, guided first run, adaptive refresh behavior, and accessibility notes.
See [Provider Security, Qualification, and Costs](PROVIDER_SECURITY_AND_COSTS.md)
for remote consent, secret recovery, qualification states, and price provenance.

## End a work session

Confirm the top bar says `Saved`, then run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_toyougen.ps1
```

Closing the browser does not stop the local server. The stop script preserves
project data and shuts down only the process recorded by ToYouGen.
