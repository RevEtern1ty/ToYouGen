# Troubleshooting

Start with the browser **Doctor** page or run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\doctor_toyougen.ps1
```

Doctor output is safe to copy into a support report because it shows only
whether secrets are configured, never their values.

## The setup script fails

Confirm Python 3.10 or newer is installed and available as `py -3` or `python`.
Then rerun `setup_toyougen.ps1`. Review
`output\.toyougen\logs\setup.log` for the exact package error.

If `.venv` was only partially created, rename it for investigation before
running setup again. Do not remove a working environment during an active job.

## The start script says the environment is missing

Run `setup_toyougen.ps1` once from the repository root. The launchers deliberately
do not install packages during normal startup.

## The port is occupied

First run `stop_toyougen.ps1` in case a recorded instance is still active. If
another application owns the configured port, choose a different port in
Settings or start temporarily with:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_toyougen.ps1 -Port 8877
```

Do not stop an unknown process solely to free the port.

## The browser does not open

Read the URL printed by `start_toyougen.ps1` and open it manually. Check
`output\.toyougen\logs\server-error.log`, then run Doctor. The server listens on
`127.0.0.1`, so a remote device cannot open it.

## Starting again reports an unhealthy recorded process

Run `stop_toyougen.ps1`, wait for `ToYouGen stopped`, and start again. The stop
script targets only the PID recorded in `output\.toyougen\server.json`.

## FFmpeg or TTS shows a warning

This is expected during text-only work. For the **Audio** workspace, configure
FFmpeg when importing compressed audio or encoding AAC, or use WAV output for a
tool-free local mock workflow. Configure TTS secrets only in Application
Settings; never paste API keys into project fields.

## Render is blocked or the output fails validation

Open **Doctor**, then confirm both `ffmpeg -version` and `ffprobe -version`
succeed. If FFmpeg is not on `PATH`, set the full `ffmpeg.exe` path in top-bar
**Settings**; `ffprobe.exe` must be in the same directory. The build must include
`libx264` and AAC support.

If tools are ready but the plan is blocked, rebuild approvals and manifests in
this order: final script, active scene scripts, Audio timing manifest, Visual
asset manifest. Missing visuals require either an approved primary asset or the
operator-enabled visible placeholder mode. A stale revision is deliberately
not reused.

For an FFmpeg stage failure, open the render job log. It records the argument
array, exit code, and bounded stderr excerpt. Paths with spaces do not require
manual quoting. Fix the reported input or codec issue and start again; matching
scene intermediates resume by checksum.

For a media-validation failure, review the failed checks for container, H.264,
AAC, resolution, FPS, duration, audio sync, subtitles, loudness, true peak, and
checksum. The failed file stays in revision history for diagnosis but never
becomes current and is not copied to export. See
[Local Video Rendering](VIDEO_RENDERING.md).

If readiness reports `render.duration_limit`, the validated render is longer
than `video.max_duration_sec`. Shorten scene timing or raise the validated
project limit, rebuild the plan, render again, and rerun export readiness. There
is no silent duration override.

## Doctor reports a Windows path-budget warning

ToYouGen storage uses native long-path operations and compact quality-report
directories, so the warning does not by itself mean project data is unreadable.
It means an external tool may reject a future derived path. Prefer a shorter
application data root before large media jobs. Do not manually rename revision,
quality, job, or render folders; their semantic IDs are stored in metadata.

## An upload or job is rejected before it starts

Uploads require an exact positive `Content-Length`, the configured size limit,
and enough free disk space for the staged file plus reserve. A disconnect or
validation error removes the partial `.part` file automatically. Retry only
after correcting the reported length, size, signature, or disk-space issue.

Generation and rendering use a bounded queue. A `job queue is full` response
means the configured running-plus-queued capacity is occupied; wait for active
work or cancel a queued job. Do not repeatedly resubmit the same task ID.

## A provider request fails

Check project provider, model, endpoint, timeout, and retry settings. `mock`
requires no endpoint or key. `local_http` requires a loopback HTTP(S) endpoint.
`remote_http` requires a public HTTPS endpoint and explicit consent for the
canonical hostname displayed in Settings. Provider requests ignore environment
proxies and reject a redirect, final URL, or DNS result that leaves the saved
scope. Transient network failures are retried; validation and authorization
failures require a configuration change.

If Settings reports a blocked legacy remote endpoint, the stored provider is
still `local_http` but its URL is not loopback. Choose `remote_http`, verify the
displayed hostname, check consent, and save. If the service is actually local,
replace the URL with `localhost`, `127.0.0.1`, or `::1` instead. The application
never infers consent or silently reclassifies the old setting.

`NOT_CONFIGURED` means a required endpoint, consent, or secret is missing.
`NOT_TESTED`, `STALE`, or `EXPIRED` means there is no current qualification
evidence for this exact configuration. Live qualification never runs
automatically. An `UNKNOWN` or `EXPIRED` price has no usable amount; refresh the
versioned catalog from its official source before relying on an estimate.

If a Windows secret cannot be decrypted, do not edit the ciphertext or paste a
key into a project file. Delete the stored key in Application Settings while
running as the intended Windows user, then enter it again. A non-Windows
portable fallback is plaintext, requires explicit consent, and should be used
only on a trusted single-user system.

## A visual import is rejected

Confirm the filename has no directory components and the extension matches the
real file signature. Scene images support PNG, JPEG, and WebP; clips support
MP4, MOV, and WebM and require readable `ffprobe` metadata. A thumbnail must be
an image, approximately 16:9, and at least 1280x720. Low-resolution scene
visuals, duplicates, transparency, and missing license notes are warnings shown
before approval.

The optional `local_http` visual provider accepts only a loopback URL from
`TOYOUGEN_VISUAL_ENDPOINT`. If it is unavailable, switch back to `mock` or use
manual import; saved originals and approvals are unaffected.

## Unsaved or conflicting text appears

Wait for the top-bar indicator to reach `Saved`. If a recovery dialog opens,
compare the local text with the current server copy before choosing. Restoring a
local copy is explicit; approvals are not restored or granted automatically.

A `409` conflict means another revision was saved after the editor loaded.
Refresh to keep the server revision, or explicitly restore the local buffer and
save it as the new revision.

## A project is broken or missing

Open **Doctor** and use only the action shown for the detected issue. Prefer
Repair or Archive before recovery trash. Use Rebuild registry only after
reviewing the listed folders; a snapshot of the previous registry is kept.

Do not fix `topics.yaml`, `topic.yaml`, job JSON, approval JSON, or lock files by
hand. Manual edits can break identity and hash checks.

## A backup will not restore

- `checksum` or `file list` errors mean the archive is corrupt or modified.
- `unsafe backup member` means path traversal or a symbolic link was detected.
- `target already exists` means the restore would overwrite current state.
- `unsupported backup schema` means the archive belongs to an incompatible
  version.

Keep the failed archive unchanged. If the source project still opens, create and
verify a new backup. See [Backup and Recovery](BACKUP_AND_RECOVERY.md).

## What to include in a support report

- The Doctor status and failed check messages.
- The application URL and configured port, but no secret values.
- The relevant timestamp from `server-error.log`.
- Project topic ID, current stage, and health.
- Backup ID or recovery move ID when applicable.
- The exact action immediately before the problem.
