# Release Backup and Restore

## What a `.tygbackup` protects

The backup format contains project data, outputs, and optionally exports. Its
manifest records the size and SHA-256 of every member. Creation, inspection,
and restore stream file contents; restore validates the member list, sizes,
checksums, archive limits, compression ratios, and safe paths before publishing
any restored file.

Provider API keys are never included. Cache files and service logs are also
excluded because they are not required to restore a project.

## Create a backup

One project:

```powershell
.\backup.ps1 -Topic my_video
```

All projects:

```powershell
.\backup.ps1
```

Include exports:

```powershell
.\backup.ps1 -Topic my_video -IncludeExports
```

Backups are written to `%LOCALAPPDATA%\ToYouGen\backups` by default. Keep at
least one copy on another physical device or in trusted encrypted storage. A
backup is qualified only when the command reports `checksum_verified: true`.

`update.ps1` creates a verified all-project backup before changing source or
dependencies.

## Restore without overwriting data

Restore never writes over an existing project. The safest workflow restores to
a new topic ID:

```powershell
.\restore.ps1 `
  -BackupId "my_video-20260801T120000Z-ab12cd34.tygbackup" `
  -TargetTopic "my_video_recovered"
```

For a multi-project backup, also pass `-SourceTopic`. Validate the recovered
copy in the browser before archiving the old project.

## Full runtime disaster-recovery copy

To preserve the complete local configuration, stop ToYouGen and copy the whole
`%LOCALAPPDATA%\ToYouGen` directory to encrypted storage. This snapshot includes
`secrets`, so it requires stricter protection than a `.tygbackup` and must never
be sent as a support bundle.

To recover a full snapshot:

1. Install the same or a newer compatible application version.
2. Stop the server.
3. Restore the snapshot to a separate absolute data root.
4. Run `doctor.ps1 -DataRoot <path>`.
5. Start the application only after Doctor validates the root.

The message `schema created by a newer release` means the data requires a newer
ToYouGen version. Do not edit the schema marker manually.
