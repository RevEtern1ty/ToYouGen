import json

import cli.commands.prompt_commands as prompt_commands
from cli.commands.prompt_commands import handle_prompt
from cli.parser import build_parser


def test_prompt_cli_set_get_history_render_and_restore(tmp_path, monkeypatch, capsys):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(prompt_commands, "OUTPUT_DIR", output_dir)
    first_file = tmp_path / "prompt_1.json"
    second_file = tmp_path / "prompt_2.json"
    vars_file = tmp_path / "vars.json"
    _write_json(
        first_file,
        {
            "system_template": "System {{ topic }}",
            "user_template": "User {{ topic }}",
        },
    )
    _write_json(
        second_file,
        {
            "system_template": "Second {{ topic }}",
            "user_template": "Template {{ topic }}",
        },
    )
    _write_json(vars_file, {"topic": "Demo"})

    _run(["prompt", "set", "demo", "--stage", "outline", "--file", str(first_file)])
    first = _last_json(capsys)
    _run(["prompt", "set", "demo", "--stage", "outline", "--file", str(second_file)])
    second = _last_json(capsys)
    _run(["prompt", "history", "demo", "--stage", "outline"])
    history = _last_json(capsys)
    _run(["prompt", "restore", "demo", "--stage", "outline", "--revision", first["revision_id"]])
    restored = _last_json(capsys)
    _run(["prompt", "render", "demo", "--stage", "outline", "--vars-file", str(vars_file)])
    rendered = _last_json(capsys)

    assert first["revision_id"] != second["revision_id"]
    assert {item["revision_id"] for item in history["revisions"]} == {
        first["revision_id"],
        second["revision_id"],
    }
    assert restored["revision_id"] == first["revision_id"]
    assert rendered["rendered_system"] == "System Demo"
    assert rendered["rendered_user"] == "User Demo"


def _run(command: list[str]) -> int:
    args = build_parser().parse_args(command)
    return handle_prompt(args)


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def _last_json(capsys):
    output = capsys.readouterr().out
    return json.loads(output)
