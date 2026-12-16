# UI and UX Architecture

## Product model

ToYouGen presents a guided seven-stage workflow while preserving the existing
revision, approval, quality, media, render, and export services:

1. Project
2. Research
3. Write
4. Review
5. Produce
6. Render
7. Deliver

The default project route opens the overview. It summarizes progress, explains
the next recommended action, and links directly to the relevant workspace. Raw
provider and storage controls remain available through progressive disclosure.

## Frontend boundaries

- `index.html` owns the persistent application shell and dialogs.
- `app.js` coordinates navigation, API requests, actions, and rerendering.
- `views.js` contains escaped HTML renderers for product screens.
- `state.js` owns navigation state, dirty-state protection, and workflow labels.
- `i18n.js` loads, selects, and formats the active locale.
- `field-help.js` is the central metadata registry for settings help.
- `help-content.js` defines the Help Center information architecture.
- `tutorial.js` owns the resumable First Video Guide.
- `styles.css` provides the responsive product system and visible focus states.

The frontend remains dependency-free and is served by the loopback application.
Server-side routes continue to call application services directly; no normal UI
operation shells out to the CLI.

## Information architecture

Global destinations are Projects, Settings, Help, Doctor, Jobs, and Backups.
Project destinations follow the seven-stage workflow. Technical editors such as
prompt templates are secondary modes inside their user-facing stage.

Normal screens use human-readable titles and status labels. Internal project,
revision, job, and artifact identifiers are retained for URLs, API contracts,
auditability, and technical details, but are not primary interface copy.

## Interaction rules

- One primary action per task region.
- Empty states explain why the screen is empty and where to go next.
- Destructive operations require a preview or explicit confirmation.
- Stale results explain which earlier stage changed.
- Basic settings expose common choices; Advanced exposes provider and engine
  configuration.
- Remote-provider consent appears only for a non-loopback endpoint.
- Secret fields never display a stored value.

## Safety boundaries

The UI does not weaken backend invariants. Optimistic concurrency, immutable
revisions, approvals, stale-state propagation, editorial and fact-check gates,
streaming upload limits, known-root folder opening, backup safety, render media
validation, and export integrity remain server-enforced.

Folder and media actions accept semantic targets or revision identifiers, never
an arbitrary local filesystem path from the browser. The final-video endpoint
supports a single HTTP byte range so native HTML video controls can seek without
granting general file access.

## Responsive and accessibility baseline

The layout uses a flexible rail, bounded reading widths, wrapping action groups,
responsive grids, and mobile stacking. Primary controls have a minimum 44 pixel
target, keyboard focus is visible, dialogs are labelled, status is not conveyed
by color alone, and video elements have accessible labels.

Automated contracts cover localized copy, translation parity, field-help
coverage, guided workflow structure, and the absence of raw internal IDs in
normal project creation. A manual browser pass is still required for release
sign-off whenever the execution environment permits loopback browser control.
