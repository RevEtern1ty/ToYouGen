# ToYouGen

ToYouGen is a local workspace for producing narrated videos. Start with a brief
and sources, edit and approve the outline and scripts, add narration and visuals,
then render a video and export a package with its inputs and revision history.
Repurpose Studio can turn approved project material into versioned digital
products and listing drafts.

## Try the demo

[Download the source ZIP](https://github.com/RevEtern1ty/ToYouGen/archive/refs/heads/main.zip),
extract it and open the folder that contains this README. Choose **one** option.
The first setup downloads dependencies. The example runs locally without an
account, API key or external model.

| What you have | How to start |
| --- | --- |
| Windows and [64-bit Python](https://www.python.org/downloads/windows/) | Double-click **try_toyougen.cmd**. Python 3.14 is recommended. |
| [Docker](https://docs.docker.com/engine/network/drivers/host/) with Compose v2 | Run `docker compose up --build` in the extracted folder. Use Linux or enable **Host networking** in Docker Desktop 4.34+ with Linux containers. The image includes FFmpeg and ffprobe. |
| [uv](https://docs.astral.sh/uv/) on Linux, macOS or Windows | Run `uv run --no-project --python 3.14 --with-requirements requirements-lock.txt python -m ui.demo` in the extracted folder. uv can install Python for this command. |

Open **<http://127.0.0.1:8766/>** if the browser stays closed. Keep the
terminal open. The demo has its own data folder and uses a different port
from the regular workspace.

1. In **How a bicycle hub works**, change **Title** to *Why a bicycle wheel spins*.
2. Select **Save draft**, wait for the confirmation, then select **Approve**.
3. Choose **View history** to compare revisions or **Open scenes** to generate
   a scene plan. Reopen the demo to continue from your saved work.

The sample includes local notes and a generated outline. Mock audio uses
test tones and mock visuals use sample images. Real narration needs an
imported recording or a configured voice provider. The
[first-video guide](docs/FIRST_VIDEO_GUIDE.md) covers the path to export.

Press **Ctrl+C** to stop. Windows and uv keep projects in `.toyougen-demo`
in your home folder. Compose stores them in a named volume. Use
`docker compose down` to remove the container and keep that volume.
Compose shares the host network so the server can bind to loopback.
If port 8766 is busy, stop the other demo or append `--port 0` to the native
launcher command and use the printed URL.

### Reopen the demo offline

Keep the extracted folder and the installation from your first run. The local
example has no renewal date. It does not need a current provider price list.

| First setup | Next launch without downloads |
| --- | --- |
| Windows | Double-click **try_toyougen.cmd** again. It checks the local package versions and skips installation when they match. Keep the original Python installation and `.venv`. |
| Docker | Run `docker compose up --no-build --pull never` from the same directory. Keep the image and the named volume. |
| uv | Run `uv run --offline --no-project --python 3.14 --with-requirements requirements-lock.txt python -m ui.demo`. Keep the Python installation and uv cache. |

Replacing Python, clearing the cache or removing the image can require a new
setup. Back up your work before changing versions. Paid integrations depend
on their providers and may require a separate price or compatibility check.

## Run your own workspace

Use the release archive or open a checkout of the matching release revision.
Extract the archive before running its commands. The first install needs Python
3.11 or newer and access to a Python package index. Python, a browser, and the
built-in mock text provider are sufficient for the first editorial walkthrough.
FFmpeg and ffprobe are needed for MP4 rendering.

### Windows

Use a supported Windows 11 release with 64-bit Python 3.14 for a new install.
Open PowerShell in the extracted ToYouGen directory and run both commands.
The second opens your browser when the local server is ready.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -LegacyMode Skip
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

Open <http://127.0.0.1:8765/> if the browser stays closed. Use `-Port 8877` with
`start.ps1` if that port is in use, and then open <http://127.0.0.1:8877/>.
Run `stop.ps1` to stop the server. Projects are kept in `%LOCALAPPDATA%\ToYouGen`
by default. The release installation guide covers custom paths and legacy data.
[Windows release installation](docs/RELEASE_INSTALLATION.md)

### Linux or macOS source checkout

Run these commands from the source directory in a POSIX-compatible shell, then
open <http://127.0.0.1:8765/>. Use the same `TOYOUGEN_RUNTIME_ROOT` each time to
keep access to your projects. Press Ctrl+C in the terminal to stop the server.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lock.txt
export TOYOUGEN_RUNTIME_ROOT="$PWD/../ToYouGen-data"
.venv/bin/python -m ui.operator_cli migrate
.venv/bin/python -m ui.app
```

The packaged Windows bootstrap and the manual source launch use the same local
browser workspace. macOS is a manual source path and is outside the Windows
bootstrap qualification.

## First review

1. If **Doctor** opens, select **Open Projects**. On a manual launch that skipped
   runtime initialization, complete **Back up and migrate** first.
2. Select **Create video project** and enter a title, a central question, and an
   audience. For example, use *How a bicycle hub works* and *Curious cyclists*.
3. Open **Write**, click **Generate** on **Outline**, and wait for the job.
   Edit the title, click **Save draft**, and then click **Approve**.
4. Open **History** under **Review** to see how generated and approved revisions
   are recorded. Reopening the browser preserves the project and revision history.

A fresh installation defaults to deterministic mock output. The walkthrough
needs no API key or separate model. The user guide covers the full path through scene
scripts, offline quality checks, media, and export. You can also use Help in the
application for the guided first-video workflow.
[First-video user guide](docs/BROWSER_MVP_FIRST_VIDEO.md)

## Architecture

- `ui/frontend/` renders the browser workspace and calls typed local HTTP routes
  in `ui/backend/`.
- `core/application/` owns generation, edits, approval, validation, render,
  export, and the optional Repurpose workflow. Supported production CLI commands
  delegate to the same services.
- `core/domain/` defines revisions, dependencies, and production contracts.
  `core/infrastructure/` persists them as local files with guarded paths.
- `core/production/` connects text providers and runs media processing. The
  older product pipeline under `core/pipeline/` is a compatibility surface.

The text provider can use an explicitly configured local model or a supported
remote service. Local quality reports compare claims with supplied evidence.
The architecture guides explain how the browser, providers, and stored revisions
connect. [Project map](docs/PROJECT_MAP.md) · [Production pipeline](docs/CANONICAL_PRODUCTION_PIPELINE.md)

## Command line

Use the Python environment created during installation. Set
`TOYOUGEN_RUNTIME_ROOT` to the same absolute directory as the browser.
On Windows with the default installation, run the following in PowerShell
from the project root.

```powershell
$env:TOYOUGEN_RUNTIME_ROOT = Join-Path $env:LOCALAPPDATA "ToYouGen"
$env:Path = "$PWD\.venv\Scripts;$env:Path"
```

On Linux or macOS, keep the runtime variable from the source setup above and
activate the environment with `. .venv/bin/activate`.

### Try a local project

Use a fresh project ID for each walkthrough. These commands create an outline
without contacting a provider. The history includes the generated revision ID.

```sh
python -m cli.main doctor --json --strict
python -m cli.main project create hub --title "How a bicycle hub works"
python -m cli.main config validate hub --json
python -m cli.main prompt list hub
python -m cli.main regenerate outline hub --mock
python -m cli.main artifact history hub --kind outline
python -m cli.main jobs list --topic hub
```

Open **Projects** and select **How a bicycle hub works** to review the outline.
Approve the revision in the browser or use the ID from the history as described
in the [CLI guide](docs/CLI_REFERENCE.md). The next stage uses the approval.

```sh
python -m cli.main regenerate scene-plan hub --mock
python -m cli.main production inspect hub
python -m cli.main production readiness hub
python -m cli.main topic backup hub --include-output
```

A new project will report missing production requirements. Review the
scripts, sources and media before rendering. [Video rendering](docs/VIDEO_RENDERING.md)
explains the FFmpeg workflow. [Backup and recovery](docs/RELEASE_BACKUP.md)
covers the Windows tools.

### Choose the right workflow

| Goal | Entry point |
| --- | --- |
| Review and export a real video | Browser workspace and `production` commands |
| Review an outline, a scene or a final script | `artifact`, `regenerate`, `quality` and `export final-script` |
| Check a previous project | [Import Text Factory history](docs/CLI_REFERENCE.md#import-text-factory-history) |
| Create printables and listing drafts | [Repurpose Studio](docs/REPURPOSE_USER_GUIDE.md) |
| Exercise batch steps locally | `run --mock` and the [batch examples](docs/CLI_REFERENCE.md#batch-pipeline) |

The compatibility pipeline creates mock media for tests. Its `video` and
`all` modes do not produce a playable release video. Its sidecar files include
`script.pdf.json`, `audio.json`, `images/image.json`, `video.json`,
`shorts/shorts.json` and `metadata.json`. Use the production workflow to
render and verify an MP4.

## Development checks

With the locked dependencies installed, run the following from the project root.
Use a fresh shell with no personal runtime selected for development tests.

```sh
python -m pip check
python scripts/check_repository_language.py
python -m pytest -q -p no:cacheprovider
```

Run `python -m pytest -q -rs tests/test_demo.py` to check a fresh start and
restart. With FFmpeg and ffprobe on PATH, the second test creates an MP4 and
checks the exported file hashes, audio, subtitles and duration. The
[first-visit workflow](.github/workflows/demo.yml) drives Chrome against a
disposable Compose volume and starts the Windows launcher separately.

The [Windows workflow](.github/workflows/quality.yml) also checks long paths,
real FFmpeg output, browser contracts and a reproducible installation archive.
Provider tests that require credentials are opt-in. The [changelog](CHANGELOG.md)
tracks changes to supported workflows and delivery.
