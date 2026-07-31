# Windows Installation

This guide installs ToYouGen as a local Windows application. The normal daily
workflow does not require editing YAML or JSON files.

## Requirements

- Windows 10 or Windows 11.
- Python 3.10 or newer available as `py -3` or `python`.
- A modern browser.
- Internet access during the first setup so Python packages can be installed.

FFmpeg and a TTS provider are optional at this stage. Doctor reports warnings
until they are configured; text-only work remains available.

## First setup

1. Open the ToYouGen folder in File Explorer.
2. Right-click `setup_toyougen.ps1`, select **Run with PowerShell**, and wait for
   `ToYouGen setup is complete`.
3. If Windows blocks the script, open PowerShell in the folder and run:

   ```powershell
   powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup_toyougen.ps1
   ```

The setup creates an isolated `.venv` inside the project and installs only the
packages listed in `requirements.txt`. Its detailed log is written to
`output\.toyougen\logs\setup.log`.

Do not run the setup script for ordinary daily use. Run it again only after
requirements change or when Doctor reports a damaged Python environment.

## First start

Double-click `start_toyougen.cmd`. ToYouGen starts in the background and opens
`http://127.0.0.1:8765/` in the default browser. It is local-only and does not
listen on the network.

On the first run, Doctor opens automatically. Review every check, then open
**Settings**, confirm the runtime directories and provider defaults, and save.
Warnings for FFmpeg or TTS are expected until those production stages are
configured.

Application settings are stored in ignored local runtime files under
`data\.toyougen`. Provider secrets are stored separately and are never returned
to the browser after saving.

## Start and stop commands

For normal use:

```powershell
.\start_toyougen.cmd
```

For a specific port or a start without opening a browser:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_toyougen.ps1 -Port 8877 -NoBrowser
```

To stop ToYouGen cleanly:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_toyougen.ps1
```

The start script prevents duplicate instances, checks that the selected port is
free, waits for a health response, and records the exact process in
`output\.toyougen\server.json`. The stop script asks that recorded server to
shut down gracefully before using an exact-process fallback.

## Command-line Doctor

If the browser cannot open, run:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\doctor_toyougen.ps1
```

Doctor checks Python, dependencies, writable runtime directories, provider
configuration, FFmpeg, TTS, the configured port, and the project registry. It
prints actions for every warning or blocked check without exposing secrets.

See [Troubleshooting](TROUBLESHOOTING.md) when a check does not pass.
