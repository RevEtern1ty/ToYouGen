# Update the Local ToYouGen Release

## Standard update

```powershell
.\update.ps1
```

The script performs these guarded stages:

1. validate the installation and runtime root;
2. refuse dirty tracked source;
3. create and verify an all-project `.tygbackup`;
4. stop the confirmed ToYouGen process safely;
5. update source with `git pull --ff-only` when Git source is present;
6. verify the requirements-lock checksum and synchronize exact dependencies;
7. run idempotent schema migration and Doctor;
8. restart only when requested by the selected mode.

For a custom managed root:

```powershell
.\update.ps1 -DataRoot "D:\ToYouGen Data"
```

## Stage controls

```powershell
.\update.ps1 -NoRestart
.\update.ps1 -StartAfterUpdate
.\update.ps1 -SkipSourceUpdate -SkipDependencies -NoRestart
```

Skip flags are for already qualified inputs, not a way to bypass a failed
release check. The source-bootstrap artifact still requires package-index access
for a fresh dependency installation.

## Schema compatibility

Migrations are idempotent and create their marker only after success. A release
refuses data written by a newer unsupported schema. Always keep the verified
pre-update backup until the updated application and a representative export have
been checked.

## Failure and recovery

The pre-update backup is created before source or dependency changes. If a later
stage fails, the script exits nonzero, preserves user data, and does not run
`git reset --hard`.

1. Read the update and installation logs.
2. Run `.\doctor.ps1`.
3. Correct the external cause, such as package-index or FFmpeg access.
4. Retry only with a clean tracked source revision.
5. If data recovery is required, restore the verified backup under a new topic
   or separate runtime root and validate it before replacing anything.

Never overwrite the only project copy and never delete the pre-update backup
until recovery has been rehearsed.
