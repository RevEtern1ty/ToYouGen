# Install the Local ToYouGen Release on Windows

## Delivery model

`1.0.0-rc.1` is delivered only as a Windows source bootstrap. It creates an
isolated Python virtual environment and runs the local web application through
PowerShell launchers. It is not an offline installer or a portable executable
bundle. See `ADR-001-WINDOWS-DELIVERY.md` for the decision and support boundary.

## Prerequisites

- Windows 10 or 11;
- 64-bit Python 3.10 or newer, available through `py -3` or `python`;
- internet access to a configured Python package index for a fresh install;
- Git only when `update.ps1` must update a source checkout;
- compatible FFmpeg and ffprobe executables for media rendering;
- enough free storage for source media, renders, exports, and backups.

The archive does not embed Python, wheels, FFmpeg, or ffprobe. An installation
without package-index access is unsupported by this artifact.

## Verify the release archive

Place the ZIP and its sibling checksum in one directory, then compare:

```powershell
Get-FileHash `
  .\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip `
  -Algorithm SHA256
Get-Content `
  .\ToYouGen-1.0.0-rc.1-windows-source-bootstrap.zip.sha256
```

Extract the verified archive to a normal user-writable directory. Do not run it
from inside the ZIP, `Program Files`, a network share, or a directory controlled
by another user.

## Standard installation

From the extracted ToYouGen directory:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

The installer validates Python, verifies `requirements-lock.txt` against
`requirements-lock.sha256`, creates `.venv`, installs exact dependency
versions, initializes the managed runtime, and runs Doctor. By default, user
state is stored under:

```text
%LOCALAPPDATA%\ToYouGen\
```

Installation failure caused by an unreachable package index is explicit and
nonzero. Check proxy, TLS, and package-index settings plus `logs\install.log`.

## Existing development data

Use one migration mode explicitly:

```powershell
.\install.ps1 -LegacyMode Copy
.\install.ps1 -LegacyMode Skip
```

`Copy` imports compatible legacy project state without deleting the source.
`Skip` starts with an empty managed runtime. To use another absolute location:

```powershell
.\install.ps1 -DataRoot "D:\ToYouGen Data"
```

Symlinks, junctions, and reparse-point roots are rejected.

## Start and stop

```powershell
.\start.ps1
.\stop.ps1
```

For a specific loopback port without opening the browser:

```powershell
.\start.ps1 -NoBrowser -Port 8877
```

An optional shortcut can be created during installation:

```powershell
.\install.ps1 -CreateShortcut
```

The server supports loopback single-user operation only. Do not expose it
through a proxy or bind it to a non-loopback address.

## FFmpeg and providers

Doctor reports whether a compatible FFmpeg/ffprobe pair is available. Install a
pair separately or select `ffmpeg.exe` in Settings; `ffprobe.exe` must belong to
the same tool set. Media production remains blocked until both validate.

Provider credentials are optional and local. Mock and manual workflows work
without paid calls. Live-provider qualification requires explicit credentials,
authorization, and budget and is outside the release package qualification.

## Reproducible package build

From a clean tracked revision:

```powershell
.\build_release.ps1
```

The build refuses tracked modifications. It creates a deterministic archive,
an archive checksum, and `release-manifest.json` containing the source revision,
delivery contract, and SHA-256 for every member.
