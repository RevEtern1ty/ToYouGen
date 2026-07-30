# Technical Decisions And Responsibilities

This document explains what the main technical components do, why the release
uses them, and which layer owns each decision.

## 1. Files Instead Of A Database

**Decision:** revisions, drafts, approvals, prompts, provenance, quality
bindings, jobs, and manifests are stored as validated JSON documents.

**Why:** the MVP is local and single-user. Files are portable, inspectable,
backup-friendly, and require no service process. Atomic sibling writes and
root-containment checks provide the consistency needed at this scale.

**Owner:** `core/infrastructure/storage/`.

**Trade-off:** this is not a multi-user transaction system. Concurrent writers
are handled by optimistic draft hashes and editor locks, not database isolation.

## 2. Immutable Revisions, Mutable Drafts

**Decision:** generated and approved content is never edited in place. Manual
work lives in a current draft with a base revision ID and SHA-256.

**Why:** generation and editorial changes have different lifecycles. Separating
them prevents regeneration from silently destroying manual work and makes
history, comparison, restore, and audit behavior deterministic.

**Owner:** domain records in `core/domain/artifacts/`; orchestration in
`core/application/artifacts/`; persistence in revision, draft, and approval
stores.

## 3. Approval Is The Downstream Gate

**Decision:** downstream generation resolves an explicit approved immutable
revision. A generated candidate does not move the approval pointer.

**Why:** the user must control what becomes source material. This also makes
selective regeneration safe: a candidate can be compared or discarded without
changing later stages.

**Owner:** `ArtifactResolutionService` and `ApprovalService`.

**Pipeline consequence:** a staged run can stop inclusively with
`--until-step`. The old one-command automatic text/media chain is not the
editorial release contract.

## 4. Legacy Files Are Derived Mirrors

**Decision:** root `outline.json`, `scenes.json`, `scene_scripts.json`, and
`script.txt` are compatibility outputs. They are not silently authoritative
after migration.

**Why:** older adapters still use file contracts, but editable state needs one
unambiguous source. `ArtifactMaterializationService` is the explicit bridge.

**Owner:** resolution and migration services read old projects; materialization
and export services write compatibility representations.

## 5. Prompt Revisions Drive Provider Calls

**Decision:** an active prompt revision is validated, rendered, persisted, and
sent to the provider. With no active revision, the old prompt builder output is
used exactly.

**Why:** prompt editing is useful only when it changes real generation.
Persisting render and response data makes results reproducible and diagnosable.

**Owner:** `core/application/prompts/` for templates and rendering;
`StructuredTextGenerationService` for provider integration.

**Trace:** artifact revisions record prompt revision, render ID, provider,
model, generation run, and configuration hash.

## 6. Selective Regeneration Produces Candidates

**Decision:** scene and scene-script regeneration creates item-specific
immutable revisions. Integration into a scene plan creates a draft. Final
reassembly creates a candidate and never overwrites the final draft.

**Why:** scope must be explicit and unrelated scenes must remain unchanged.

**Owner:** `SelectiveRegenerationService` and `ScenePlanService`.

## 7. Staleness Is Metadata, Not Deletion

**Decision:** approving upstream content marks dependent approvals stale with a
reason and upstream target ID. It does not delete downstream work.

**Why:** old output can still be useful for comparison or recovery. A visible
stale state is safer than destructive invalidation.

**Owner:** `ApprovalService`, workspace DTOs, run planning, and UI status views.

## 8. Quality Operates On A Snapshot

**Decision:** validation and fact-check write a dedicated immutable input file
and bind reports to artifact kind, revision ID, content hash, script hash,
validator version, and timestamp.

**Why:** checking `script.txt` could validate the wrong text and implicit
publishing could overwrite user output. A byte-stable UTF-8 quality input also
avoids Windows newline hash mismatches.

**Owner:** `QualityActionService` executes; `QualityReportService` evaluates
whether reports remain current.

## 9. Persistent Local Jobs

**Decision:** jobs and logs use a local ledger with progress, PID, retry lineage,
cancel request, timestamps, return code, and terminal status.

**Why:** browser refresh and app restart must not erase operational history.
Startup reconciliation marks abandoned queued or running processes interrupted.

**Contract:** a job moves through `queued`, `running`, and one of `succeeded`,
`failed`, `timed_out`, `cancelled`, or `interrupted`; cancellation first records
`cancel_requested`. Each ledger entry stores request/start/completion times,
operation and target, current stage, retry count, structured error, result
revision IDs, and stdout/stderr references. Older persisted `lost` entries are
read as `interrupted`.

**Trace propagation:** the runner passes its ID to the child process through
`TOYOUGEN_JOB_ID`. Generated revisions persist that value as
`generation_run_id`; when the process ends, the parent discovers those linked
revisions and records their IDs in the job ledger.

**Owner:** `core/service/job_service.py` and the UI job runner.

**Trade-off:** cancellation is best-effort process-tree termination. No Redis,
Celery, or distributed worker is justified for one local user.

## 10. Application Services Behind The UI

**Decision:** normal editor operations call Python application services through
structured HTTP routes. CLI subprocesses remain for compatible pipeline and
maintenance actions.

**Why:** direct services give typed validation, correct conflict responses, and
less process overhead. The UI is organized around editorial stages rather than
files.

**Owner:** `ui/backend/routes.py`, `ui/backend/server.py`, and
`ui/frontend/`.

## 11. Local Security Model

**Decision:** bind to `127.0.0.1`, reject unsafe external binding unless
explicit, validate Host and Origin, cap payloads at 2 MB, validate identifiers,
enforce root containment, redact secrets, and use argument-array subprocesses.

**Why:** local software still receives HTTP and filesystem input. Secure defaults
prevent common DNS-rebinding, traversal, oversized-input, and shell-injection
failures without pretending to provide internet-facing authentication.

**Owner:** UI server validation, domain ID validators, storage path helpers,
diagnostics redaction, and command builders.

## 12. Hybrid Video Package

**Decision:** export approved text and trace metadata plus folders for manual
voice, visuals, subtitles, and thumbnail. Readiness distinguishes missing media
from missing approvals or quality.

**Why:** script production is ready before professional media automation is.
The package creates a reliable handoff without overstating automation.

**Owner:** `VideoPackageService`.

## 13. CLI As A Stable Operational Surface

**Decision:** one coherent command tree exposes diagnostics, projects,
planning, artifacts, prompts, regeneration, quality, jobs, config, and export.

**Why:** every browser action needs a diagnosable local equivalent, and CI needs
machine-readable query output. Duplicate legacy command groups are avoided.

**Owner:** `cli/parser.py`, lazy `cli/dispatcher.py`, and focused command
modules.

## 14. Test Strategy

**Decision:** use isolated filesystem roots and deterministic mock providers,
plus one loopback provider contract. The release gate includes a complete
editable E2E and a full suite.

**Why:** storage behavior, path safety, prompt traceability, draft survival,
restart persistence, and export integrity are cross-layer risks that unit tests
alone cannot prove.

**Owner:** `tests/`, with the mandatory flow in
`tests/test_text_factory_mvp_e2e.py`.
