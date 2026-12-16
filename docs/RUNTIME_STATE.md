# Runtime State

ToYouGen keeps local topic data and generated artifacts out of source control.

## Local-only paths

These paths are runtime state and should remain untracked:

- `topics.yaml`
- `data/`
- `output/`
- `exports/`
- `core/config/app.local.yaml`

`topics.yaml` is the local topic registry. `data/` contains topic inputs such as
`topic.yaml`, `config.yaml`, and `context.txt`. `output/` contains generated
pipeline artifacts, locks, run results, and manually imported assets.
`exports/` contains immutable first-video production packages.

`topics.yaml` is intentionally absent from a fresh clone. The application
treats a missing registry as empty and creates it atomically with the first
project. `topics.example.yaml` is the tracked empty schema example; copying it
is optional because no manual bootstrap is required.

The topic registry, queue, and lock documents are schema-validated and fail
closed when malformed. Registry, queue, lock, and pipeline-result writes use
same-directory temporary files followed by atomic replacement; their paths are
resolved from the repository root rather than the current shell directory.

## Commit hygiene

Before committing code changes, verify that runtime paths are not tracked:

```powershell
git ls-files data output exports topics.yaml
```

The command should print nothing. `topics.example.yaml` is intentionally
tracked but is not runtime state. If the command above prints files, remove
them from the Git index with `git rm --cached` while keeping local copies on
disk.

For a normal working tree check:

```powershell
git status --short
```

Runtime files may exist locally, but they should not appear as tracked
modifications in feature commits.

## Smoke workflows

Smoke scripts may create, delete, or regenerate local topics and outputs. Run
them only when intentional, and treat their resulting `data/`, `output/`, and
`topics.yaml` changes as local runtime state.
