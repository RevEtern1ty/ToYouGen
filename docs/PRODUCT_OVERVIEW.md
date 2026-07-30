# Product Overview

## Product

ToYouGen Editable Text Factory is a local editorial workspace for creators who
use language models to develop long-form video scripts. It makes generation
repeatable and traceable while keeping approval under human control.

## User Problem

Ordinary prompt-and-copy workflows lose provenance, mix generated and edited
text, and make regeneration dangerous. A creator cannot easily answer which
prompt produced a paragraph, whether a report still matches the current script,
or which manual edit will be overwritten.

ToYouGen solves this by separating immutable generated revisions, editable
drafts, explicit approvals, and compatibility exports.

## Release Scope

The MVP includes project lifecycle, prompt versioning, outline and scene
editing, per-scene script generation, final assembly, quality reports,
persistent local jobs, browser workflow, and a hybrid first-video package.

The MVP is not a collaboration server, cloud service, publishing platform, or
professional media renderer. It has no user accounts because the supported
deployment is one user on loopback.

## Primary Workflow

1. Create a project and add trusted context.
2. Review or customize an active prompt.
3. Generate and approve an outline.
4. Generate, edit, reorder, and approve scenes.
5. Generate, edit, and approve scene scripts independently.
6. Assemble and edit the final script.
7. Validate and fact-check the selected revision.
8. Export a traceable package.
9. Attach voice, visuals, subtitles, and thumbnail manually.

## Product Principles

- Human approval controls progression.
- Manual drafts survive generation failures and retries.
- Every generated result remains inspectable.
- Quality is always tied to a specific content snapshot.
- The UI presents editorial concepts before storage internals.
- Missing media is reported honestly.
- Local security is secure by default, not an optional hardening step.

## Success Criteria

A release is acceptable when the mandatory editable E2E passes, the full suite
passes in isolation, a user can complete the workflow through the browser, and
the exported manifest identifies every approved source and missing manual asset.

