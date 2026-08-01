# Backup and Recovery

ToYouGen separates ordinary editing recovery, project recovery actions, and
portable backup archives. Every destructive-looking UI action is explicit and
keeps a reversible copy where practical.

## Backup archives

Backups use the `.tygbackup` extension and are stored in the configured backup
directory, `backups` by default. Each ZIP archive contains a versioned manifest
with every included path, size, and SHA-256 checksum.

Before a backup is listed as valid, ToYouGen verifies:

- the supported backup schema;
- a complete, duplicate-free member list;
- file sizes and SHA-256 checksums;
- safe relative paths with no absolute path or `..` traversal;
- absence of symbolic-link members;
- valid project and registry metadata.

Project backups include project data and generated output. Exports are optional
because they can be large. All-project backups include every registered project.

## Create a backup

From Projects, use **Backup** for the selected project. From top-bar **Backups**,
choose a project or create an all-project backup. Keep the reported backup ID in
support notes when investigating a failure.

The application never writes API keys into a backup. Operator secrets live in a
separate runtime file outside project backup contents.

Before relying on a backup for cleanup or upgrade work, rehearse it. The
rehearsal route extracts the archive into an isolated temporary directory,
validates containment, checksums, and project metadata, and then removes the
temporary copy. It reports `runtime_modified: false` and never changes the
registry, project data, or output:

```text
POST /api/operator/backups/<backup_id>/rehearse
{}
```

## Restore a backup

1. Open **Backups**.
2. Inspect the archive and confirm `VERIFIED`.
3. Select the source project stored in the archive.
4. Enter a target topic ID.
5. Confirm the restore.

ToYouGen refuses to overwrite an existing data, output, export, or registry
target. Resolve the conflict by archiving/deleting the unwanted target first or
choose a new topic ID.

When source and target IDs match, all included project roots are restored. When
they differ, only inputs and configuration are restored, the title gains
`(copy)`, and generated state starts clean. This prevents copied revisions,
approvals, or prompts from retaining the original project identity.

## Doctor and project recovery

Doctor detects malformed or missing registry entries, unregistered data,
orphaned output, interrupted initialization, invalid metadata, corrupt approvals
or jobs, missing revisions, stale locks, and incomplete exports.

Actions have deliberately narrow meanings:

- **Repair** fixes the identified registry, metadata, approval/job, or lock
  issue and keeps a snapshot or quarantined original.
- **Detach** removes only the registry entry and preserves project folders.
- **Archive affected state** moves only the path reported by that issue, such as
  an incomplete export.
- **Archive project** changes a valid project's status and is reversed with
  **Unarchive**.
- **Move to recovery trash** requires the exact topic ID and moves project roots
  before removing the registry entry.
- **Restore** on a recoverable move returns its paths and registry entry to their
  original locations. It refuses to overwrite any new state.
- **Rebuild registry** scans valid data folders and keeps a snapshot of the
  previous registry. Invalid folders are reported as skipped.

Recovery moves and registry snapshots live under `backups\recovery`. Do not
manually rearrange that directory while ToYouGen is running.

## Retention cleanup

Storage inventory protects project data, current and historical project output,
exports, backups, active jobs, active render work, and pinned items. Only
classified cache, staged-upload, log, diagnostic, and inactive render
intermediate files are eligible for retention cleanup.

Cleanup requires a persisted preview followed by exact plan-ID confirmation.
The plan expires after 24 hours. Every file is rechecked immediately before
deletion and changed or newly protected files are skipped. Cleanup removes
contained files individually and writes an audit record; it is not recoverable.
Create and rehearse a backup before deleting any material operator state. See
[Production Reliability Contracts](QUALITY_BUILD_RELIABILITY.md) for the API
and default retention periods.

## Failure rules

- Never edit a `.tygbackup` archive to make it pass validation.
- Never extract a backup manually into `data` or `output`.
- Never delete recovery trash until the restored project has been opened and
  checked.
- If a restore reports a checksum, traversal, or schema error, keep the archive
  unchanged and create a new backup from the source if it is still available.
- If both the registry and project folders are damaged, create a filesystem copy
  of `data`, `output`, and `backups` before applying recovery actions.
