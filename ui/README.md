# ToYouGen Browser UI

The browser workspace is the canonical production interface for ToYouGen. It
uses typed application services for project editing, generation, quality,
Audio, Visuals, Render, export, settings, backup, recovery, and diagnostics.
The frontend does not build shell commands for production work.

## Run

```powershell
.\.venv\Scripts\python.exe -m ui.app
```

The server accepts loopback hosts only. `--host` supports `127.0.0.1`,
`localhost`, and `::1`; the default port is 8765.

## Architecture

```text
ui/app.py                         local loopback server entry point
ui/backend/routes.py              HTTP/static routing and compatibility routes
ui/backend/workspace_api.py       typed non-production feature dispatch
ui/backend/production_handler.py  canonical command HTTP adapter
ui/frontend/                      browser application
```

`ProductionCommandService` is shared by the HTTP adapter and production CLI.
The project snapshot route is `GET /api/topics/<topic>/production`. Generation,
quality, render, and export actions pass through versioned application commands
and persist effective project/render specifications.

The snapshot also carries the schema-versioned seven-stage workflow derived
from artifacts, approvals, freshness, jobs, readiness checks, and exports. The
frontend renders this backend state and progressively discloses the selected
stage's advanced screens.

`/api/command` and `/api/run` remain compatibility endpoints but are not used by
the current frontend. They must not gain new production behavior.

## Legacy Tk UI

`ui/views`, `ui/widgets`, and `ui/core` belong to the deprecated Tk surface.
Launching `python -m ui.views.main_window` prints the migration notice. Removal
is not before 2026-12-01 and version 1.2.0 and requires a separate parity review.
Use `python -m ui.app`; advanced legacy maintenance actions remain available
through `python -m cli.main` during the transition.

Topic deletion remains an explicit CLI maintenance operation:

```powershell
python -m cli.main delete topic <topic> --yes
```

See [Canonical Production Pipeline](../docs/CANONICAL_PRODUCTION_PIPELINE.md)
for command contracts, migration, dependency rules, and dynamic-use evidence.
See [Workflow UX Contract](../docs/WORKFLOW_UX_CONTRACT.md) for workflow state,
first-run, adaptive polling, responsive, and accessibility behavior.
See [Provider Security, Qualification, and Costs](../docs/PROVIDER_SECURITY_AND_COSTS.md)
for local/remote endpoint consent, secret metadata, qualification state, and
pricing provenance shown by Settings.
