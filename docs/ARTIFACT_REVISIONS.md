# Versioned Text Artifacts

This document defines the file-based artifact lifecycle introduced for safe text
editing. It covers the backend foundation only; no editor UI or media revision
support is part of this contract.

## Lifecycle

Editable text follows this lifecycle:

```text
generated revision -> current draft -> materialized manual revision -> approval
```

- A generation step always creates a new immutable revision.
- A draft is the only mutable editing record.
- Saving an existing draft is a compare-and-swap operation.
- A normal draft save preserves editor metadata and stale state. Stale state can
  only be cleared by explicitly rebasing or restoring the draft.
- Approving a draft first creates an immutable `manual_edit` revision, then
  points `approved.json` at that revision.
- Approval never points at mutable draft content.
- Generation never writes a draft and never moves an approval pointer.

## Supported Kinds

`ArtifactKind` initially supports:

- `outline`
- `scene_plan`
- `scene` with a required scene id
- `scene_script` with a required scene id
- `final_script`

`ArtifactRef` separates the kind from an optional item id. New kinds can be
added without changing the revision, draft, or approval store contracts.

## Storage Layout

The authoritative records live below:

```text
output/<topic>/text_factory/artifacts/
  outline/
    revisions/<revision_id>/revision.json
    drafts/current.json
    approved.json
  scene_plan/
    revisions/<revision_id>/revision.json
    drafts/current.json
    approved.json
  scenes/<scene_id>/
    revisions/<revision_id>/revision.json
    drafts/current.json
    approved.json
  scene_scripts/<scene_id>/
    revisions/<revision_id>/revision.json
    drafts/current.json
    approved.json
  final_script/
    revisions/<revision_id>/revision.json
    drafts/current.json
    approved.json
```

Provenance events are stored under:

```text
output/<topic>/text_factory/provenance/
```

Topic ids, artifact ids, revision ids, and every constructed path are validated.
All artifact paths, including nested revision/draft/approval and legacy mirror
paths, are resolved again against the configured output root. Existing symlink
components cannot redirect storage outside that root.

## Record Contracts

Every record has `schema_version: 1` and a self-identifying topic, artifact kind,
and artifact id. Unsupported schema versions fail closed.

Revision records include:

- immutable revision identity and optional parent revision;
- UTC creation timestamp;
- canonical JSON SHA-256 of the content;
- generated, manual, restored, or migrated source;
- generation run, prompt revision, provider, and model when available;
- status and extensible metadata;
- embedded content.

Draft records include:

- base revision id and base content hash;
- current content hash;
- UTC update timestamp;
- validation state;
- editor and provenance metadata;
- embedded working content.

Approval records include:

- approved revision id and content hash;
- UTC approval timestamp;
- approval source;
- actor, comment, stale state, and other metadata.

Load operations validate schema, record identity, and content hashes. Invalid
JSON, hash mismatches, and records stored under the wrong artifact path are
rejected as integrity errors.

## Immutability And Concurrency

Revision creation uses an exclusive revision directory. A duplicate revision id
raises `FileExistsError`; existing content is never replaced.

Draft writes use a sibling lock file plus atomic replacement. Creating a draft
requires that no current draft exists. Updating a draft requires
`expected_current_content_sha256`. If the persisted hash differs, the operation
raises `ArtifactConflictError` and leaves the newer draft unchanged.

There is no unconditional low-level current-draft write API. Approval snapshots
the draft before materialization and verifies it again before moving the
approval pointer. A concurrent edit aborts approval with
`ArtifactConflictError`.

All JSON records and compatibility mirrors are written with the repository's
atomic storage helpers. A failed draft write preserves the previous record and
releases its lock. Related selected and top-level JSON mirrors are published as
one rollback-safe file group.

## Approval And Staleness

`ApprovalService` verifies that the target revision exists and that the approval
hash matches it. Changing an upstream approval marks existing downstream
approvals and drafts stale:

```text
outline -> scene_plan -> scene -> scene_script -> final_script
```

A stale approval is rejected by normal resolution. Explicit compatibility
materialization may preserve it as a mirror during regeneration; it does not
silently move the pointer.

When no approval exists, the newest generated revision is active. Regeneration
therefore marks a draft based on an older revision stale without changing its
content. When an approval exists and remains unchanged, regeneration does not
make a draft based on that approved content stale.

## Resolution Order

For normal reads, `ArtifactResolutionService` resolves content in this order:

1. approved revision;
2. newest immutable revision;
3. legacy selected or top-level artifact.

Drafts are deliberately excluded. Unapproved manual work cannot leak into a
pipeline run.

The text pipeline uses this resolver for upstream inputs. Generated output is
recorded before compatibility files are materialized. If an approval exists,
the approved content remains selected even after regeneration.

Every pipeline invocation creates one stable `generation_run_id`. Outline,
scene plan, individual scene, scene script, and final script revisions from that
invocation carry the same run id plus provider and model metadata. Prompt
revision metadata identifies the active versioned prompt for outline,
scene-plan, scene, and scene-script revisions. It remains null for the final
script because assembly is local and does not invoke a prompt.

## Legacy Compatibility

The following files remain supported:

| File | Role after versioned records exist |
| --- | --- |
| `outline.json` | Compatibility mirror |
| `scenes.json` | Compatibility mirror |
| `scene_scripts.json` | Compatibility aggregate mirror |
| `script.txt` | Compatibility mirror for downstream asset steps |
| `text_generation/*_selected.json` | Compatibility mirrors and legacy fallback |
| candidate files and raw responses | Derived generation diagnostics |

Before migration, legacy selected/top-level files are readable fallbacks.
`ArtifactMigrationService` can explicitly import matching legacy files as
`migrated` revisions and create initial approvals. It is idempotent and fails
closed when a top-level file disagrees with its selected counterpart.

After a revision or approval exists, records under `text_factory/artifacts` are
authoritative. Compatibility files can be recreated from the resolved active
revision and must not be edited as the source of truth.

## Application Services

- `ArtifactRevisionService`: create generated or typed revisions, get, list.
- `ArtifactDraftService`: create, read, CAS-save, restore, detect staleness
  against the active revision, and mark drafts stale.
- `ApprovalService`: approve revisions, materialize and approve drafts, resolve
  approved content, and propagate stale state.
- `ArtifactHistoryService`: list revision summaries, produce unified diffs, and
  restore a revision as a draft.
- `ArtifactResolutionService`: resolve approved/latest/legacy content.
- `ArtifactCompatibilityService`: publish legacy mirrors without changing
  revisions, drafts, or approvals.
- `ArtifactMigrationService`: explicitly import legacy topic outputs.

## Current Limits

- Storage is local and file based; shared network filesystems are not supported.
- There is one current draft per artifact.
- Concurrency uses a local lock file and content-hash CAS, not collaborative
  editing or merge resolution.
- Comparison is a deterministic unified text/pretty-JSON diff.
- Media revisions, browser prompt editing, job queues, accounts, and database
  storage are out of scope.
