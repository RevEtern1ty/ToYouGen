# Runtime State

ToYouGen keeps local topic data and generated artifacts out of source control.

## Local-only paths

These paths are runtime state and should remain untracked:

- `topics.yaml`
- `data/`
- `output/`
- `core/config/app.local.yaml`

`topics.yaml` is the local topic registry. `data/` contains topic inputs such as
`topic.yaml`, `config.yaml`, and `context.txt`, plus prompt revisions, editable
artifact drafts, approvals, and revision snapshots. `output/` contains generated
pipeline artifacts, locks, run results, browser-editor input files under
`output/.ui_inputs/`, and UI command job records under `output/.jobs/`.

Topic package backups created by `topic backup` are local runtime artifacts too.
By default they go under `backups/`; smoke workflows write them under
`output/.smoke_backups/`. Packages are ZIP files with a manifest, topic source
files, and optional generated output.

Publish/export package directories created by `export package` are also local
runtime artifacts. They are commonly written under `output/exports/` or
`output/.smoke_exports/` and contain copied deliverables plus
`export_manifest.json` and `PUBLISH_CHECKLIST.md`.

The topic registry, queue, lock documents, and job records are schema-validated
where they are read and fail closed when malformed. Registry, queue, lock,
job-record, and pipeline-result writes use same-directory temporary files
followed by atomic replacement; their paths are resolved from the repository
root rather than the current shell directory.

## Commit hygiene

Before committing code changes, verify that runtime paths are not tracked:

```powershell
git ls-files data output topics.yaml
```

The command should print nothing. If it prints files, remove them from the git
index with `git rm --cached` while keeping local copies on disk.

For a normal working tree check:

```powershell
git status --short
```

Runtime files may exist locally, but they should not appear as tracked
modifications in feature commits.

## Smoke workflows

Smoke scripts may create, delete, or regenerate local topics and outputs. UI
commands may also create `output/.jobs/` records, topic backup commands may
create `.toyougen-topic.zip` packages, and export package commands may create
publish directories with `export_manifest.json` and `PUBLISH_CHECKLIST.md`. Run
them only when intentional, and treat their resulting `data/`, `output/`,
`backups/`, and `topics.yaml` changes as local runtime state.
