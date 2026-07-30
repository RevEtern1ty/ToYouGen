# ToYouGen Local UI

Small standard-library web UI for local ToYouGen administration.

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
- Run `python -m cli.main topic export <topic> --file <path> --json`.
- Run `python -m cli.main topic backup <topic> --dir <dir> --json`.
- Run `python -m cli.main topic import --file <path> [--topic <target>] --json`.
- Run `python -m cli.main topic restore --file <path> [--topic <target>] --yes --json`.
- Run `python -m cli.main export readiness <topic> --profile text|youtube --json`.
- Run `python -m cli.main export package <topic> --dir <dir> --profile text|youtube --json`.
- Run `python -m cli.main config validate <topic> --json`.
- Run `python -m cli.main config get <topic> --json`.
- Run `python -m cli.main config set <topic> <dot.key> <yaml-scalar-value> --json`.
- Run `python -m cli.main artifact tree --product <product> --json`.
- Run `python -m cli.main artifact current <topic> --product <product> --json`.
- Run `python -m cli.main artifact stale <topic> --product <product> --json`.
- Run `python -m cli.main artifact thumbnail <topic> --file <path> --json`.
- Run `python -m cli.main artifact import <topic> <artifact_key> --to draft --file <path> --json`.
- Save textarea content to a controlled `output/.ui_inputs/` file and import it
  as an editable artifact draft.
- Run `python -m cli.main artifact approve <topic> <artifact_key> --json`.
- Run `python -m cli.main artifact diff <topic> <artifact_key> --from legacy --to approved --json`.
- Run `python -m cli.main artifact publish <topic> <artifact_key> --from approved --product <product> --json`.
- Run `python -m cli.main artifact history <topic> <artifact_key> --json`.
- Run `python -m cli.main artifact restore <topic> <artifact_key> <revision_id> --to draft|approved --json`.
- Save textarea content to `output/.ui_inputs/` and activate it with
  `python -m cli.main prompt import <topic> <purpose> --file <path> --json`.
- Run `python -m cli.main prompt validate <topic> <purpose> --json`.
- Run `python -m cli.main prompt diff <topic> <purpose> --json`.
- Run `python -m cli.main prompt export <topic> <purpose> --file <path> --json`.
- Run `python -m cli.main prompt history <topic> <purpose> --json`.
- Run `python -m cli.main prompt restore <topic> <purpose> <revision_id> --json`.
- Run `python -m cli.main quality report <topic> --json`.
- Run `python -m cli.main quality report <topic> --json --strict`.
- Run `python -m cli.main regenerate downstream <topic> <artifact_key> --product <product> --mock --plan --json`.
- Run `python -m cli.main regenerate downstream <topic> <artifact_key> --product <product> --mock --fail-fast`.
- Record every browser command as a job under `output/.jobs/` and return its
  `job_id` in the response/log panel.
- Inspect recorded jobs with `python -m cli.main job list/status/logs/cancel/retry`.
- Inspect recorded jobs from the Jobs tab with list, status, logs, follow logs,
  cancel, and retry actions.
- Run maintenance commands from the Maint tab: show locks, lock/unlock steps or
  artifacts, clean a step or all output, and run mock update/update-file.
- Manage the topic queue from the Maint tab: add the active topic, list the
  queue, run queued topics in mock mode, and clear the queue.
- Run environment doctor and inspect the active topic from the Topic tab.
- Run `python -m cli.main run <topic> --dry-run --mock --product <product>`.
- Run `python -m cli.main run <topic> --mock --product <product>`.
- Run `python -m cli.main run <topic> --resume-from auto --mock --product <product>`.
- Add optional `--from-step <step>` and `--until-step <step>` to Run commands
  through backend-provided step selectors.
- Show compact State and Jobs tab summaries parsed from JSON stdout, including
  downstream regeneration plans, publish follow-up guidance, editable artifact
  revision history, editable artifact import/approve/diff/publish actions, job
  status, job logs, and confirmed job retry reports.
  Follow logs polls `/api/job-snapshot`, so refreshing stdout/stderr does not
  create additional job records.
- Edit prompt template text and editable artifact draft text in browser
  textareas; the backend writes controlled runtime input files and then calls
  the same CLI import commands. Prompt templates can also be imported from or
  exported to workspace-relative files.
- Validate active prompt templates, compare them against built-in prompts, and
  manage active template files from the State tab.
- Export, back up, import, and restore topic packages from the Topic tab.
- Check publish readiness and build publish/export package directories from the
  Topic tab. The Topic tab summary lists required/optional deliverables, missing
  required reasons, publish handoff tasks, and the YouTube thumbnail policy. It
  can attach a thumbnail image before readiness/package checks.
- View effective topic config and set known topic config leaf keys through the
  State tab without raw YAML edits.
- Show command, status, stdout, stderr, return code, and duration.
- Show the recorded `job_id` for later CLI inspection.
- Clear and copy command logs from the logs panel.
- Keep real/prod mode disabled.

Out of scope for this simple web UI: rich schema-aware JSON editors, databases, persistent backend session state, external API calls, real/prod runs, and server-sent/WebSocket log streaming.

## Safety

- Uses only Python standard library modules.
- Builds subprocess commands as list args.
- Loads allowed products, run/delete steps, and artifact keys from `/api/contract`.
- Uses `sys.executable`.
- Runs commands with `cwd` set to the project root.
- Uses `PYTHONIOENCODING=utf-8`.
- Does not use `shell=True`.
- Rejects POST command requests when a browser `Origin` header does not match
  the request `Host`.
- Stores command job records only under `output/.jobs/`.
- Stores inline editor input files only under `output/.ui_inputs/`.
- Does not touch secrets, `.env` files, API keys, credentials, pipeline logic, or external services.
