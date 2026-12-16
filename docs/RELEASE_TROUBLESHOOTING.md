# Troubleshoot the Local Release

## Start with Doctor

```powershell
.\doctor.ps1
```

To create a redacted local support bundle:

```powershell
.\doctor.ps1 -ExportSupport
```

Review the reported runtime root, Python, schema, FFmpeg/ffprobe pair, provider
state, port, and recent logs. Support bundles exclude secrets and project media.

## Python is not found

Install 64-bit Python 3.11 or newer with the Python Launcher, open a new
PowerShell session, and rerun `install.ps1`. If an existing `.venv` points to
Python 3.10, stop the app and rename `.venv` before reinstalling. The virtual
environment contains installed packages and the managed project root is separate.

## Dependencies cannot be installed

The Windows source bootstrap requires internet access to a configured Python
package index. It is not an offline bundle. Verify proxy, TLS, DNS, and index
configuration. Then inspect the managed `logs\install.log` and retry. Do not
disable checksum verification or substitute arbitrary dependency versions.

## Requirements checksum mismatch

Do not install. Re-extract the verified release archive and make sure
`requirements-lock.txt` and `requirements-lock.sha256` came from the same
package. A modified lock file is outside the supported release boundary.

## Unsafe path or junction error

Choose a normal local directory owned by the current user, such as
`%LOCALAPPDATA%\ToYouGen` or `D:\ToYouGen Data`. Symlinks, junctions, reparse
points, relative paths, and roots controlled by another user are rejected.

## Port is already in use

Stop the owning application or select another loopback port:

```powershell
.\start.ps1 -Port 8877
```

## A PID is recorded but health checks fail

Run Doctor and inspect the process details. The normal stop command refuses to
terminate a process whose identity cannot be confirmed. After verifying that
the recorded PID is the ToYouGen process, use:

```powershell
.\stop.ps1 -ForceRecordedProcess
```

## FFmpeg is missing or rendering fails

Install a compatible FFmpeg/ffprobe pair or select `ffmpeg.exe` in Settings.
Confirm that `ffprobe.exe` is from the same distribution, rerun Doctor, and
inspect the specific job log. Never claim a render passed when real-media tests
were skipped because the tool pair was unavailable.

## Data was created by a newer schema

Install the newer compatible ToYouGen release. Do not edit schema markers or
downgrade project files manually. Restore a verified backup to a different
runtime root if recovery investigation is required.

## Update stopped

`update.ps1` refuses dirty tracked source, non-fast-forward updates, failed
backups, dependency errors, failed migrations, or failed Doctor checks. It does
not run `git reset --hard`. Preserve the error log and follow
`RELEASE_UPDATE.md` before retrying.

## Uninstall

```powershell
.\uninstall.ps1
```

The default operation preserves user data. Read the confirmation carefully
before requesting any data removal and keep an independently verified backup.
