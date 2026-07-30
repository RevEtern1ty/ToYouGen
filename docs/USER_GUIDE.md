# User Guide

## Start

Run `python -m cli.main doctor --json --strict`, then
`python -m ui.app`. Open `http://127.0.0.1:8765`.

## Projects

Create a project in the Projects view. Add factual source material to its
context field or `data/<topic>/context.txt`. Archive hides inactive work without
deleting it. Rename checks both data and output destinations before moving
anything. Delete requires explicit confirmation.

## Prompts

Choose a stage, edit system and user templates, declare variables, validate,
save, and activate the revision. Render Preview shows the exact provider input.
Saving does not need to activate a template. Reset returns the stage to its
built-in backward-compatible prompt.

## Artifacts

Each stage has Preview, Edit, Diff, History, Approval, and Dependencies views.
Save creates or updates a draft. Approval creates an immutable snapshot. Restore
creates a new revision based on history; it never edits the old revision.

If a stale-write warning appears, reload the current base and reapply the
intended change. This warning protects newer work.

## Scenes

Reorder scenes in the editor. Add or remove scenes only through the structured
scene controls so IDs and ordering remain valid. Regenerating one scene creates
a candidate; use the integration action to place it into the scene-plan draft.
Other scenes remain unchanged.

## Scene Scripts

Select a scene, generate a script, edit its draft, and approve it. Regenerating
another scene cannot replace the first scene's draft. Final assembly reads only
approved per-scene revisions.

## Final Script

Assembly creates a generated final-script revision. Edit it as a draft and
approve when ready. Reassembly creates another candidate and leaves the manual
draft untouched.

## Quality

Validation checks structure and unsafe placeholders. Fact-check compares claims
with local project evidence and explicitly reports that internet verification
was not performed. A stale badge means the report hash or revision does not
match the selected target. Quality never publishes `script.txt`.

## Jobs

The Jobs view shows status, progress, logs, return code, cancellation request,
and retry lineage. Browser refresh does not erase records. A process that was
running when the app stopped is marked interrupted/lost on startup rather than
reported as still running.

## Export

Build a video package after final approval and current quality checks. Attach
voiceover, per-scene images, thumbnail, or subtitles through supported
attachment actions. Read `manifest.json` before production; it lists checksums,
source revisions, current quality, and missing assets.

## Recovery

Back up `data`, `output/<topic>/text_factory`, and `exports` before destructive
maintenance. Revision, draft, approval, prompt, provenance, and job documents
are ordinary local files and can be inspected without a database.

