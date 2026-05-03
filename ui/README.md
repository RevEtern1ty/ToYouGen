# ToYouGen Local UI

Small standard-library web UI for local ToYouGen administration.

The UI uses the existing CLI as its backend contract. It does not import or call pipeline functions directly.

## Run

From the project root:

```bash
python -m ui.app
```

Optional host and port:

```bash
python -m ui.app --host 127.0.0.1 --port 8765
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
- Run `python -m cli.main run <topic> --dry-run`.
- Run `python -m cli.main run <topic> --mock`.
- Show command, status, stdout, stderr, and return code.
- Keep real/prod mode disabled.

## Safety

- Uses only Python standard library modules.
- Builds subprocess commands as list args.
- Uses `sys.executable`.
- Runs commands with `cwd` set to the project root.
- Uses `PYTHONIOENCODING=utf-8`.
- Does not use `shell=True`.
- Does not touch secrets, `.env` files, API keys, credentials, pipeline logic, or external services.
