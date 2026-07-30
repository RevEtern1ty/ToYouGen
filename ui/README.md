# ToYouGen Local Browser Workspace

Start from the repository root:

```powershell
.\.venv\Scripts\python.exe -m ui.app
```

Open `http://127.0.0.1:8765`.

The UI covers Projects, Prompt, Outline, Scenes, Scene Scripts, Final Script,
Quality, Jobs, Diagnostics, and Export. Editor operations use application
services and persistent local stores. Pipeline and maintenance commands use safe
argument arrays without `shell=True`.

The server is designed for one local user. It validates Host, Origin, request
size, identifiers, and filesystem roots. Keep the default loopback bind.
External binding requires `--allow-external` and does not add authentication.

The explicit destructive CLI equivalent remains:

```text
python -m cli.main delete topic <topic> --yes
```

See `README.md`, `docs/USER_GUIDE.md`, and `docs/CODE_DECISIONS.md` for the
complete workflow and security model.
