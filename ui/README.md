# ToYouGen Local UI

Small standard-library web UI for local ToYouGen administration.

The current project workspace includes revisioned text production, scene audio,
scene visual slots, thumbnail approval, local FFmpeg rendering, media
validation, readiness checks, and immutable export packages. Source originals
remain untouched; the UI uses separate generated previews and preserves
revision history across replacement or detachment.

The UI uses the existing CLI as its backend contract. It does not import or call pipeline functions directly.
The active topic is frontend state only: the browser chooses a topic, confirms it, and sends that topic with every topic-specific command.

## Run

From the project root:

```powershell
.\.venv\Scripts\python.exe -m ui.app
```

Optional host and port:

```powershell
.\.venv\Scripts\python.exe -m ui.app --host 127.0.0.1 --port 8765
```

Install dependencies first:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Quick environment checks:

```powershell
.\.venv\Scripts\python.exe -c "import yaml; print('yaml ok')"
.\.venv\Scripts\python.exe -m cli.main list
```

## Structure

```text
ui/
  app.py
  backend/
    server.py
    routes.py
    command_builder.py
    command_runner.py
    topics_reader.py
    validation.py
    response.py
  frontend/
    index.html
    styles.css
    app.js
```

## Current Scope

- Load topics from `topics.yaml` for the dropdown.
- Confirm one active topic before running topic-specific commands.
- Create a topic with `python -m cli.main init <topic>`, optionally adding `--overwrite`, refresh topics, and make it active after success.
- Run `python -m cli.main list`.
- Run `python -m cli.main delete topic <topic> --yes`.
- Run `python -m cli.main status <topic>`.
- Run `python -m cli.main health <topic>`.
- Run `python -m cli.main config <topic>`.
- Run `python -m cli.main run <topic> --dry-run --mock --product <product>`.
- Run `python -m cli.main run <topic> --mock --product <product>`.
- Run `python -m cli.main run <topic> --resume-from auto --mock --product <product>`.
- Assemble approved audio and visuals into a revision-bound YouTube 1080p MP4
  through the Render screen, with persistent progress, cancellation, logs,
  resume markers, subtitles, ffprobe validation, preview, and history.
- Include a matching validated video, render manifest, validation report, and
  final SRT in the immutable first-video export package.
- Show command, status, stdout, stderr, return code, and duration.
- Clear and copy command logs from the logs panel.
- Keep real/prod mode disabled.

Out of scope for this simple web UI: clean, locks, update, job history, databases, persistent backend session state, external API calls, and real/prod runs.

## Safety

- Uses only Python standard library modules.
- Builds subprocess commands as list args.
- Uses `sys.executable`.
- Runs commands with `cwd` set to the project root.
- Uses `PYTHONIOENCODING=utf-8`.
- Does not use `shell=True`.
- Does not touch secrets, `.env` files, API keys, credentials, pipeline logic, or external services.
