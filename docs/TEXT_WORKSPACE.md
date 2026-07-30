# Editable Text Workspace

The editable Text Workspace is a backend-first application and local HTTP API
over the versioned artifact foundation. It does not introduce a second storage
model: revisions, current drafts, and approval pointers under
`output/<topic>/text_factory/artifacts/` remain authoritative.

## Architecture

`core/application/workspace/` contains the application boundary:

- `TopicWorkspaceService` assembles one safe workspace read model.
- `ArtifactEditorService` provides draft-first reads, compare-and-swap saves,
  approval, history, compare, and restore primitives.
- `OutlineEditorService` validates and edits the outline.
- `SceneEditorService` edits individual scenes and composes the scene plan.
- `SceneIdentityService` gives legacy scene arrays stable identifiers.
- `SceneScriptEditorService` edits and approves scripts by stable scene id.
- `FinalScriptEditorService` edits the final text and assembles a new immutable
  revision from approved scene scripts.
- `ArtifactCompareService` exposes revision comparison without storage access in
  the HTTP layer.

`ui/backend/workspace_api.py` maps the local API onto these services. The
existing `/api/command`, `/api/run`, topic list, contract, and static routes
remain available.

## Workspace Read Model

`GET /api/topics/{topic_id}/workspace` returns:

- registry metadata and topic status;
- context character, word, line, and fact counts plus a bounded excerpt;
- active prompt summaries for `outline`, `scene_plan`, and `scene_script`;
- outline, active scenes, individual scene scripts, and final script;
- validation and fact-check summaries;
- a whitelisted generation status summary;
- revision, draft, approval, and stale state for every returned artifact.

Raw internal paths, full prompt templates, fact-check evidence, and pipeline
artifact path maps are intentionally omitted.

## Editing Semantics

Reads are draft-first. If no draft exists, the service reads the approved
revision, latest revision, or a compatible legacy artifact in that order.

Every draft update requires `expected_content_sha256`. A stale precondition
raises `ArtifactConflictError` and the API returns `409 Conflict`. The first
manual `scene_script` or `final_script` draft may be created when no artifact
exists by sending 64 zeroes as the expected hash. This value is a missing-content
sentinel, not the hash of stored content.

Saving never triggers generation, changes approval, or writes a generated
revision. Approval is a separate explicit request. Approving an upstream
artifact uses the artifact dependency graph to mark downstream drafts and
approval pointers stale without deleting or replacing their content.

Assembly creates a new immutable `final_script` revision from non-stale approved
scene scripts in active scene order. Each script is validated against its scene.
An existing final-script draft remains untouched. Assembly does not approve the
new revision or move the active approval pointer; stale state continues to be
derived from approved upstream changes.

## Scene Identity And Deletion

Scene ids are storage-safe, stable identifiers independent of array position.
Legacy arrays with missing, unsafe, or duplicate ids are normalized
deterministically. Matching legacy scene scripts are migrated by original array
position. Reordering only changes the scene plan order.

Deletion is reversible for the MVP:

- the scene is removed from the active scene-plan draft;
- remaining scenes receive contiguous order values;
- the individual scene draft is marked `soft_deleted`;
- revisions, approvals, scripts, and history are retained.

The last active scene cannot be deleted. Delete requests require `confirm: true`
and expected hashes for both the scene plan and individual scene.

## HTTP Routes

```text
GET    /api/topics/{topic_id}/workspace

GET    /api/topics/{topic_id}/outline
PUT    /api/topics/{topic_id}/outline/draft
POST   /api/topics/{topic_id}/outline/approve
GET    /api/topics/{topic_id}/outline/revisions
POST   /api/topics/{topic_id}/outline/restore

GET    /api/topics/{topic_id}/scenes
POST   /api/topics/{topic_id}/scenes
GET    /api/topics/{topic_id}/scenes/{scene_id}
PUT    /api/topics/{topic_id}/scenes/{scene_id}/draft
DELETE /api/topics/{topic_id}/scenes/{scene_id}
POST   /api/topics/{topic_id}/scenes/reorder
POST   /api/topics/{topic_id}/scenes/{scene_id}/approve
POST   /api/topics/{topic_id}/scenes/approve-all

GET    /api/topics/{topic_id}/scene-scripts/{scene_id}
PUT    /api/topics/{topic_id}/scene-scripts/{scene_id}/draft
POST   /api/topics/{topic_id}/scene-scripts/{scene_id}/approve

GET    /api/topics/{topic_id}/final-script
PUT    /api/topics/{topic_id}/final-script/draft
POST   /api/topics/{topic_id}/final-script/approve
POST   /api/topics/{topic_id}/final-script/assemble

GET    /api/topics/{topic_id}/artifacts/{kind}/{artifact_id}/compare

POST   /api/topics/{topic_id}/regenerate/outline
POST   /api/topics/{topic_id}/regenerate/scenes/{scene_id}
POST   /api/topics/{topic_id}/regenerate/scene-scripts/{scene_id}
POST   /api/topics/{topic_id}/assemble
POST   /api/topics/{topic_id}/validate
POST   /api/topics/{topic_id}/fact-check

GET    /api/jobs
GET    /api/jobs/{job_id}
POST   /api/jobs/{job_id}/cancel
```

Compare requires exactly one `left_revision_id` and one `right_revision_id`
query parameter.

Draft endpoints accept `DraftSaveRequest`:

```json
{
  "content": {},
  "expected_content_sha256": "<64 lowercase hex characters>",
  "base_revision_id": null,
  "base_content_sha256": null,
  "editor_state": {},
  "updated_by": "workspace"
}
```

Approval endpoints accept `ApprovalRequest`. A current draft is approved with
`expected_current_content_sha256`; an existing immutable revision is approved
with `revision_id`.

## API Safety

Workspace write routes require `application/json` with UTF-8 encoding and an
explicit `Content-Length`. The maximum body size is 1 MiB. Request DTOs reject
unknown fields and validate topic, artifact, scene, hash, and revision ids.
Known routes return `405` for unsupported methods.

Errors use:

```json
{
  "error": {
    "code": "ARTIFACT_CONFLICT",
    "message": "artifact changed since it was loaded",
    "details": {}
  }
}
```

The API does not expose exception tracebacks. Expected status codes include
`400`, `404`, `405`, `409`, `413`, and `415`.

Regeneration and quality routes return `202` with a persistent job record.
Clients poll `GET /api/jobs/{job_id}`. See
`docs/SELECTIVE_REGENERATION.md` for request fields, stale behavior, report
binding, job recovery, and cancellation limits.

## MVP Limitations

- The API is local and has no authentication or multi-user collaboration.
- There is no rich-text document model or WebSocket synchronization; job
  status uses polling.
- History and restore routes are currently specialized for the outline; all
  artifact revisions can still be compared through the generic compare route.
- Scene deletion does not yet provide a dedicated undelete endpoint; retained
  revisions make restoration possible in a later UI/application operation.
- Prompt summaries cover only prompt stages with managed defaults in the
  current repository.
