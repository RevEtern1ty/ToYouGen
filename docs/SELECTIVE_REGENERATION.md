# Selective Regeneration, Quality Reports, and Jobs

This document describes the artifact-level regeneration and local job runtime
used by the editable Text Workspace. The implementation builds on immutable
artifact revisions and explicit approvals; it does not replace the regular
pipeline or its compatibility outputs.

## Core Semantics

A regeneration operation:

1. Resolves every required parent from its explicit approval pointer.
2. Rejects a missing or stale approved parent.
3. Resolves the active prompt revision, or the exact revision requested by the
   caller.
4. persists prompts, raw provider responses, and candidate diagnostics.
5. Creates one new immutable generated artifact revision.
6. Leaves the current draft and approval pointer unchanged.
7. Returns the input revisions, provider metadata, and downstream impact.

Generating a candidate does not make it active. Downstream artifacts become
actually stale only when the user explicitly approves a different revision.
This keeps the approved workspace stable while a new candidate is reviewed.

Selective generation does not overwrite `*_selected.json` compatibility
mirrors. A normal full pipeline run retains its existing publication behavior.

## Operations

`SelectiveRegenerationService` provides:

- `regenerate_outline(topic_id, prompt_revision_id=None)`
- `regenerate_scene(topic_id, scene_id, prompt_revision_id=None)`
- `regenerate_scene_script(topic_id, scene_id, prompt_revision_id=None)`
- `assemble_final_script(topic_id)`

Outline regeneration has no artifact parent. Scene regeneration uses the
approved outline and the approved target scene identity. Scene-script
regeneration uses the approved outline and corresponding approved scene. Final
assembly uses the approved outline, scene plan, every scene, and every scene
script.

The existing scene-plan provider contract returns an aggregate plan. A
single-scene regeneration therefore performs one aggregate provider call,
selects and normalizes the requested scene, and persists only that scene's new
revision. It does not create revisions for other scenes or change the selected
compatibility plan. A future provider contract may reduce token usage by
accepting one scene directly.

## Dependency and Stale Model

The logical dependency graph is:

```text
outline
  -> scene_plan
  -> every scene
  -> every scene_script
  -> final_script

scene_plan
  -> every scene_script
  -> final_script

scene:<id>
  -> scene_script:<id>
  -> final_script

scene_script:<id>
  -> final_script

final_script
  -> validation
  -> fact_check
  -> TTS
  -> images
  -> video metadata
```

The scene dependency is identity-aware. Approving `scene:B` marks
`scene_script:B` and the final script stale, but does not mark
`scene_script:A` stale.

`StaleReason` values are:

- `UPSTREAM_REVISION_CHANGED`
- `PROMPT_REVISION_CHANGED`
- `CONFIG_CHANGED`
- `SOURCE_CHANGED`
- `MANUAL_EDIT`
- `PROVIDER_CHANGED`
- `MODEL_CHANGED`
- `VALIDATION_OUTDATED`

Draft and approval summaries expose the stale reason and source revision.
Stale records are retained; no draft, approval, or revision is deleted
automatically.

## Bound Quality Reports

`QualityActionService` validates or fact-checks one exact artifact revision:

- `validate_artifact(topic_id, artifact_ref, revision_id)`
- `fact_check_artifact(topic_id, artifact_ref, revision_id)`

Each immutable report records:

- topic, artifact kind, and artifact ID;
- revision ID and canonical content SHA-256;
- validator/fact-checker version and creation time;
- status, errors, warnings, and metrics.

Fact-check reports also retain structured claim and evidence-match details.
Reports are stored under the artifact:

```text
output/<topic>/text_factory/artifacts/<artifact>/quality/
|-- validation/<revision_id>/<report_id>.json
`-- fact_check/<revision_id>/<report_id>.json
```

Workspace status first looks for the latest report matching the exact approved
revision and hash. If no exact report exists, the latest historical report is
returned only as stale with `VALIDATION_OUTDATED`; it is never presented as
current. Legacy top-level script reports remain readable for compatibility and
are compared with the SHA-256 of the approved script text.

## Persistent Job Runtime

Generation and quality requests submitted through the HTTP API use
`GenerationJob` records stored outside source-controlled files:

```text
output/.jobs/
|-- <job_id>.json
`-- logs/<job_id>.log
```

The state machine is:

```text
QUEUED -> RUNNING -> SUCCEEDED
                  -> FAILED
                  -> CANCEL_REQUESTED -> CANCELLED
QUEUED -------------------------------> CANCELLED
```

Every record includes operation and target identity, timestamps, progress,
current stage, retry count, cancellation state, structured error, completed
revision IDs, metadata, log reference, and a monotonic record version.

Jobs survive browser refresh because polling reads the persisted records.
On process restart, an interrupted `RUNNING` job becomes `FAILED` with a
retryable `InterruptedJob` error. `CANCEL_REQUESTED` becomes `CANCELLED`.
Already-created immutable revisions remain listed and are never rolled back.
The MVP does not automatically resume work after a restart.

### Cancellation Boundary

Cancellation is cooperative:

- a queued job is cancelled before it starts;
- a running job records `CANCEL_REQUESTED`;
- the next stage checkpoint stops later work;
- completed revisions and reports remain intact and visible.

The current provider call and process-level timeout use threads that cannot be
terminated safely. Cancellation cannot forcibly stop a provider request that is
already executing. The request is allowed to return, then the next checkpoint
prevents later stages. The API and documentation therefore do not claim hard
cancellation.

The MVP uses an in-process daemon thread per submitted operation and
filesystem persistence. It intentionally has no Redis, Celery, distributed
worker, WebSocket, multi-user scheduler, or cross-process queue ownership.

## HTTP API

```text
POST /api/topics/{topic_id}/regenerate/outline
POST /api/topics/{topic_id}/regenerate/scenes/{scene_id}
POST /api/topics/{topic_id}/regenerate/scene-scripts/{scene_id}
POST /api/topics/{topic_id}/assemble
POST /api/topics/{topic_id}/validate
POST /api/topics/{topic_id}/fact-check

GET  /api/jobs
GET  /api/jobs/{job_id}
POST /api/jobs/{job_id}/cancel
```

Regeneration requests accept `prompt_revision_id`, `mock`, and
`max_attempts`. Assembly accepts `max_attempts`. Quality requests require
`artifact_kind`, `artifact_id`, and `revision_id`. Submission returns `202`;
clients poll the job resource until it reaches a terminal status.

`GET /api/jobs?topic_id=<topic>` filters persisted jobs by topic. Request
schemas reject unknown fields and invalid types. Missing jobs return the shared
structured `404 NOT_FOUND` response. The cancellation route takes no request
body.

## CLI

CLI generation runs synchronously through the same persisted job model:

```bash
python -m cli.main regenerate outline <topic> --mock
python -m cli.main regenerate scene <topic> --scene <scene_id> --mock
python -m cli.main regenerate scene-script <topic> --scene <scene_id> --mock
python -m cli.main assemble <topic>

python -m cli.main validate-artifact <topic> \
  --artifact-kind final_script \
  --artifact-id final_script \
  --revision <revision_id>

python -m cli.main fact-check-artifact <topic> \
  --artifact-kind final_script \
  --artifact-id final_script \
  --revision <revision_id>

python -m cli.main jobs list
python -m cli.main jobs status <job_id>
python -m cli.main jobs cancel <job_id>
```

Generation commands print the terminal job record as JSON and return a nonzero
exit code when the job does not succeed.

## Verification

`tests/test_selective_regeneration_jobs.py` covers:

- outline, one-scene, and one-scene-script regeneration;
- preservation of drafts, approvals, and unrelated revisions;
- precise downstream stale reasons;
- repeated final assembly with an existing draft;
- exact validation and fact-check binding and stale detection;
- retries, queued and stage-boundary cancellation, partial results, reload,
  and interrupted-job recovery;
- HTTP submission, polling, filtering, and structured errors;
- CLI command parsing and retry-count validation.
