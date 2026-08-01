# Production Reliability Contracts

Updated: 2026-08-01
Applies to: `Development-step-20-production-quality`
Implementation commits: `f11bbb7`, `e87ab17`, `c80b5c6`

## Scope

Phase 2 closes the production reliability findings for Windows path handling,
storage retention, upload memory use, bounded background work, video duration,
and FFmpeg discovery. The contracts in this document are fail-closed where an
operation can overwrite data, exceed a configured limit, or use an invalid
external tool.

## Windows Path Policy

`PathBudget` reports the absolute path length, longest component, configured
budgets, and whether the platform can use native long paths. The conservative
external-tool defaults are 240 characters per path and 96 characters per
component. Exceeding that budget produces an actionable Doctor warning; it does
not make ToYouGen's own long-path-safe storage operations fail.

Internal publication uses short sibling temporary names and Windows extended
paths for parent creation, replacement, existence checks, and deletion. Quality
reports now use a compact `.q` physical layout with deterministic hashed
revision and report identifiers. Legacy quality-report paths remain readable,
so existing projects do not require a destructive rename or eager migration.

Project display names and semantic identifiers remain in metadata. New compact
physical identifiers must be produced through `ShortIdAllocator`; callers must
not truncate user identifiers ad hoc. Real project directories are never
silently renamed.

Operator guidance:

1. Run Doctor after moving application data or changing a runtime directory.
2. Treat a path-budget warning as an external-tool compatibility warning.
3. Prefer a short application data root before large FFmpeg jobs.
4. Do not manually rename `.q`, revision, render, or job directories.

## Storage Inventory and Retention

The storage API classifies files across data, output, exports, backups, cache,
and logs. Project data, project history/current output, exports, and backups are
protected. Active generation jobs, active render intermediates, symbolic links,
and operator-pinned items are also protected.

Only these classes are cleanup-eligible by default:

| Class | Default retention |
|---|---:|
| `staged_upload` | 1 day |
| `cache` | 7 days |
| `render_intermediate` | 7 days |
| `job_log` | 30 days |
| `failure_diagnostic` | 30 days |
| `application_log` | 30 days |

Cleanup is a two-step contract. `POST /api/operator/storage/preview` persists an
immutable plan for 24 hours. `POST /api/operator/storage/cleanup` requires the
same plan ID in both `plan_id` and `confirmation`. Immediately before each
unlink, the service re-inventories the item and skips it if its size, timestamp,
eligibility, or protection changed. It removes individual contained files only;
there is no broad recursive delete. Results are appended to
`runtime/storage/cleanup_audit.jsonl`. Deletion is not recoverable, so create and
rehearse a backup first when the target data matters.

Pins are managed through `POST /api/operator/storage/pin`. Inventory is read
through `GET /api/operator/storage`. The service also exposes a free-space
preflight that compares required bytes with the selected runtime filesystem.

Backup rehearsal extracts an archive into an isolated temporary directory,
checks archive containment, manifest checksums, and every selected project, and
then removes the temporary copy. It does not modify the registry, project data,
or generated output. The API route is
`POST /api/operator/backups/{backup_id}/rehearse` with an empty JSON object.

## Streaming Upload Lifecycle

Binary request bodies are staged under `output/.ingest` in 64 KiB chunks. The
ingest service enforces a positive and exact `Content-Length`, the configured
asset limit, a 16 MiB disk reserve, root containment, and a rolling SHA-256. It
keeps only a 512-byte signature prefix in memory.

The staged file is inspected before publication. Publication re-reads the file
in bounded chunks, verifies the recorded size and digest, and atomically replaces
the destination. Duplicate metadata points at the prior asset ID. Normal
completion, validation failure, disconnect, size mismatch, and handler failure
all clean the `.part` file. Small source-import compatibility paths may read an
already bounded staged file after network ingest; the HTTP handler never performs
the former whole-body read.

Actionable failures include missing or invalid `Content-Length`, configured size
overflow, premature disconnect, insufficient disk space, invalid media
signature, and a staged file changing before publication.

## Bounded Resource Scheduler

Generation and render workflows share one `ResourceScheduler` in the workspace
application. The default budget is four running tasks plus 32 queued tasks, with
resource pools of two provider workers, two I/O workers, two CPU workers, and one
render worker. The global running semaphore applies in addition to each resource
pool.

Submission is non-blocking. Duplicate active task IDs and queue overflow fail
with an actionable validation error; no unbounded thread is created. Queued
cancellation releases capacity. Generation jobs preserve their persisted state,
and a rejected submission is recorded as failed. Render concurrency is one by
default. `GET /api/jobs` includes a schema-versioned scheduler snapshot with
queued/running totals and per-resource limits.

Recovery remains stage-boundary recovery: persisted job records and checksummed
artifacts prevent an operator from mistaking an interrupted in-memory task for a
completed result. Hard process termination does not resume inside an FFmpeg or
provider call.

## Video Duration Gate

`video.max_duration_sec` is enforced when the immutable render plan is created.
A plan whose computed duration exceeds the configured value is rejected before
render. Export readiness independently compares the current validated render
duration with the same configured limit and emits the structured blocker
`render.duration_limit` when it is exceeded. Equality is allowed; a missing or
non-current validated render remains blocked by the existing render readiness
checks.

There is no silent duration override in Phase 2. Shorten the scene timing or
raise the validated project setting, rebuild the plan, render again, and rerun
export readiness.

## FFmpeg and ffprobe Discovery

One resolver is used by Doctor and the audio, visual, render, and direct runner
paths. It always resolves a coherent FFmpeg/ffprobe pair in this order:

1. explicit application setting;
2. `TOYOUGEN_FFMPEG_PATH` and `TOYOUGEN_FFPROBE_PATH`;
3. application-local `tools`, `tools/bin`, `tools/ffmpeg-*/bin`, or `bin`;
4. the operating-system `PATH`.

An explicit or environment candidate is strict: a missing or invalid member
returns `INVALID` and does not silently fall through. Application-local and
`PATH` candidates may be skipped until a valid pair is found. Both tools run a
bounded five-second `-version` probe with `shell=False`; the first output line
must identify the expected executable. Resolver status is `READY`, `INVALID`,
or `UNAVAILABLE`, with checked candidates and remediation-safe error details.

## Verification Evidence

- Atomic short-path regression: 10 passed.
- Calibrated long-root browser, quality, and publication regressions: passed.
- Reliability, upload, storage, scheduler, resolver, operator, and impacted
  workflow groups: passed.
- Real FFmpeg suite: 12 passed without requiring explicit environment paths.
- Python compile and JavaScript syntax checks: passed.
- Full normal-path offline suite: 627 passed, 3 skipped.
- Full calibrated long-path offline suite: 627 passed, 3 skipped in 42.02
  seconds. The only warning was pytest's own cache directory; product paths and
  tests passed.
- No paid provider call was made.

The three skipped cases are explicitly gated provider/live tests, not reliability
failures. Test evidence is tied to the commits listed at the top of this file.

## Migration and Rollback

No automatic destructive migration runs. Existing quality reports remain
readable from the legacy layout; new reports use compact paths. Existing uploads,
jobs, render records, exports, and backups keep their public identifiers.

Rollback to a pre-Phase-2 build can still read legacy artifacts, but it may not
understand newly created compact quality-report locations or scheduler/storage
API fields. Before rollback, stop active work and create plus rehearse a backup.
Do not manually move compact report directories. Retention plans are build-local
operator state and should be recreated after either upgrade or rollback.
