# Project Map

```text
cli/
  main.py                         Lazy CLI entry point
  parser.py                       Public command contract
  dispatcher.py                   Lazy command routing
  commands/                       Focused operational adapters

core/
  domain/
    artifacts/                    Revision, draft, approval value objects
    prompts/                      Prompt stages and immutable templates
  application/
    artifacts/                    Resolve, edit, approve, compare, restore, migrate
    prompts/                      Save, activate, validate, diff, and render prompts
    generation/                   Selective regeneration and downstream plans
    quality/                      Snapshot validation and fact-check actions
    export/                       First-video package and readiness
    topic/                        Project lifecycle and safe initialization
    pipeline_operation/           Planning, update, clean, health, cluster behavior
  infrastructure/
    storage/                      Atomic file stores and root containment
    external/                     Local text-provider client
    logging/                      Structured local logging
  production/
    content/                      Outline, scenes, scripts, assembly, quality
    assets/                       Legacy/mock media adapters
    products/                     Etsy and video compatibility products
  pipeline/                       Registry, dependencies, orchestration, results
  service/                        Workspace, jobs, config, diagnostics, query DTOs

ui/
  app.py                          Loopback server launcher
  backend/                        Routes, security, command and job runners
  frontend/                       Workflow UI (HTML, CSS, JavaScript)

tests/
  test_text_factory_mvp_e2e.py    Mandatory editable release acceptance flow
  test_text_factory_editor_e2e.py Editor service acceptance flow
  test_ui_*.py                    Browser contracts, jobs, and security
  test_*service.py                Domain/application behavior

data/<topic>/                     User inputs and topic config
output/<topic>/text_factory/      Canonical revisions, drafts, approvals, prompts
output/<topic>/                   Compatibility and quality outputs
exports/<topic>/<export_id>/      Traceable production packages
topics.yaml                       Project registry
```

## Responsibility Boundaries

- Domain modules define valid records and never perform UI or process work.
- Application services implement use cases and source-of-truth rules.
- Infrastructure stores perform validated, atomic filesystem I/O.
- Production modules call providers and create generated candidates.
- Pipeline modules orchestrate registered steps but do not own editorial approval.
- Service modules assemble read models and local operational state.
- CLI and UI are adapters; they do not create alternative artifact stores.

## Canonical Storage

`output/<topic>/text_factory/artifacts/` contains immutable artifact revisions.
`drafts/` contains current editable documents. `approvals/` contains explicit
pointers. `prompts/` contains prompt revisions, active pointers, and renders.
`provenance/` records auditable events. Root output files are compatibility
mirrors only.
