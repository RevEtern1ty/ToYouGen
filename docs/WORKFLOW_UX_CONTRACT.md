# Workflow UX Contract

The browser workspace presents one versioned, backend-derived production
workflow. The frontend does not infer completion from route names, local
browser state, or the presence of a navigation item.

## Seven Production Stages

| Stage | Primary screen | Progressively disclosed screens | Completion evidence |
|---|---|---|---|
| Project | Context | Context, Prompts, Settings | Project context is available. |
| Research | Sources | Sources | At least one enabled source is persisted. |
| Write | Outline | Outline, Scenes, Scene Scripts, Final Script | The final script has a fresh approved revision. |
| Review | Quality | Quality, History | Current validation, fact-check, and content-quality checks are ready. |
| Produce | Audio | Audio, Visuals | Current audio and visual-coverage readiness checks are ready. |
| Render | Render | Render, Jobs | A current video revision has passed media validation. |
| Deliver | Export | Export | Export readiness is ready, ready with warnings, or an immutable export exists. |

Only the screens belonging to the selected production stage are disclosed in
the secondary navigation. Existing HTTP routes and artifact identifiers remain
compatible; the navigation change does not migrate stored project data.

## Versioned Backend State

`WorkflowSnapshot` schema version 1 is derived by
`core.application.workflow.state_service` from persisted workspace artifacts,
enabled sources, approval and staleness metadata, generation and render jobs,
media validation, structured export-readiness checks, and existing exports. It
contains the ordered stages, their state, next action, blockers, and compact
evidence. The canonical production snapshot and the jobs response expose the
same workflow object.

The allowed stage states are:

- `NOT_STARTED`: prerequisites are satisfied but no durable stage progress is
  present.
- `IN_PROGRESS`: durable partial evidence exists or a relevant job is active.
- `BLOCKED`: a prerequisite or current readiness check prevents progress.
- `READY`: the persisted completion evidence for the stage is current.
- `STALE`: writing or quality evidence is bound to an older dependency.
- `FAILED`: the latest relevant generation or render job failed.

Active and failed jobs override artifact-derived writing, review, and render
state. Staleness overrides apparent writing completion. Downstream Produce,
Render, and Deliver stages remain blocked until the preceding evidence is
ready. The frontend renders the returned state and blocker text; a missing or
malformed workflow snapshot fails closed rather than inventing a positive
state.

An empty project therefore reports Project `READY`, Research and Write
`NOT_STARTED`, and Review, Produce, Render, and Deliver `BLOCKED`. Project is
`NOT_STARTED` too when its context is missing.

## Runtime Refresh Budget

Job refresh uses a recursive timeout so the next request is scheduled only
after the previous request finishes:

- visible with an active generation or render job: 1,500 ms;
- visible and idle: 15,000 ms;
- hidden document: 60,000 ms;
- network failures: exponential backoff capped at 60,000 ms;
- visibility resume and relevant user actions: immediate refresh.

This replaces the former fixed one-second request stream while preserving
responsive active-job updates.

## Guided First Run

Doctor presents one ordered setup guide: confirm the data schema, review local
settings, then create or open a project. Migration is explicit and requires the
exact `MIGRATE` confirmation. If projects already exist, the migration action
creates and verifies an all-project backup first. Repeating the action against
the current schema is safe and returns the current-compatible outcome.

A newer or otherwise unsupported schema remains fail-closed. The guide does
not offer a destructive downgrade or silently open incompatible project data.

## Accessibility And Responsive Behavior

Primary controls and stage buttons have a minimum 44 by 44 CSS-pixel target.
The workspace provides visible keyboard focus, accessible stage names that
include both label and state, a live status region, and textual status labels
that do not depend on color. Long diagnostics and filesystem paths wrap inside
their panel. At narrow widths, only the seven-stage rail scrolls horizontally;
the document and main workspace do not overflow.

Automated in-app browser inspection produced the following evidence:

| Viewport | Document width | Main width | Undersized visible controls |
|---|---:|---:|---:|
| 390 x 844 | 375 / 375 | 375 / 375 | 0 |
| 768 x 1024 | 768 / 768 | 543 first run, 358 project | 0 |
| 1280 x 720 | 1280 / 1280 | 1005 first run, 790 project | 0 |
| 1920 x 1080 | 1920 / 1920 | 1645 first run, 1430 project | 0 |

The paired document values are scroll width and client width. At 390 pixels,
the stage rail intentionally has a 760-pixel scroll width inside its 375-pixel
container; all seven stage buttons are exactly 44 pixels high. The same run
verified the guided migration flow, settings save, empty-project state truth,
progressive Write navigation, a visible 3-pixel focus outline, and no browser
console warnings or errors.

## Verification And Remaining Human Evidence

The backend state fixtures cover empty, partial, stale, failed, approved,
validated-render, and completed-export paths. Frontend contract tests prohibit
local status invention and fixed-interval polling. The complete offline suite
passes with `647 passed, 3 skipped`; Python compilation and JavaScript syntax
checks pass. No paid provider request was sent.

The implementation gate is closed by deterministic and automated browser
evidence. Five recorded human usability sessions still require external
participants and were not performed or simulated. Their absence must remain
visible in future usability claims.
