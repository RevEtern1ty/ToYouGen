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
- Run `python -m cli.main list`.
- Run `python -m cli.main init <topic>`.
- Run `python -m cli.main delete <topic>`.
- Run `python -m cli.main status <topic>`.
- Run `python -m cli.main health <topic>`.
- Run `python -m cli.main config <topic>`.
- Run `python -m cli.main run <topic> --dry-run --mock --product <product>`.
- Run `python -m cli.main run <topic> --mock --product <product>`.
- Run `python -m cli.main run <topic> --resume-from auto --mock --product <product>`.
- Run `python -m cli.main clean <topic> --step <step>`.
- Run `python -m cli.main clean <topic> --all`.
- Run `python -m cli.main locks <topic>`.
- Run `python -m cli.main lock <topic> --step <step>`.
- Run `python -m cli.main unlock <topic> --step <step>`.
- Run `python -m cli.main lock <topic> --artifact <artifact>`.
- Run `python -m cli.main unlock <topic> --artifact <artifact>`.
- Run `python -m cli.main update <topic> --step <step> --mock`.
- Run `python -m cli.main update-file <topic> --file <file> --mock`.
- Show command, status, stdout, stderr, return code, and duration.
- Clear and copy command logs from the logs panel.
- Keep real/prod mode disabled.

## Safety

- Uses only Python standard library modules.
- Builds subprocess commands as list args.
- Uses `sys.executable`.
- Runs commands with `cwd` set to the project root.
- Uses `PYTHONIOENCODING=utf-8`.
- Does not use `shell=True`.
- Does not touch secrets, `.env` files, API keys, credentials, pipeline logic, or external services.
