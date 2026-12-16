"""Exercise command-line prompt selection, preview and revision handling."""

from __future__ import annotations

import json

import pytest

from cli import dispatcher
from cli.commands import prompt_commands
from cli.parser import build_parser


@pytest.mark.parametrize(
    ("arguments", "prompt_cmd"),
    [
        (["prompt", "list-stages"], "list-stages"),
        (
            ["prompt", "get", "demo", "--stage", "outline"],
            "get",
        ),
        (
            [
                "prompt",
                "render",
                "demo",
                "--stage",
                "scene_plan",
                "--variables",
                "variables.json",
            ],
            "render",
        ),
        (
            [
                "prompt",
                "save",
                "demo",
                "--stage",
                "scene_script",
                "--file",
                "template.json",
            ],
            "save",
        ),
        (
            [
                "prompt",
                "history",
                "demo",
                "--stage",
                "outline",
            ],
            "history",
        ),
        (
            [
                "prompt",
                "compare",
                "demo",
                "--stage",
                "outline",
                "--left",
                "prompt_1",
                "--right",
                "prompt_2",
            ],
            "compare",
        ),
        (
            [
                "prompt",
                "restore",
                "demo",
                "--stage",
                "outline",
                "--revision",
                "prompt_1",
            ],
            "restore",
        ),
        (
            [
                "prompt",
                "select",
                "demo",
                "--stage",
                "outline",
                "--revision",
                "prompt_1",
            ],
            "select",
        ),
        (
            [
                "prompt",
                "reset",
                "demo",
                "--stage",
                "outline",
            ],
            "reset",
        ),
    ],
)
def test_prompt_cli_parser_contract(arguments, prompt_cmd):
    args = build_parser().parse_args(arguments)

    assert args.command == "prompt"
    assert args.prompt_cmd == prompt_cmd


def test_prompt_cli_revision_preview_history_restore_and_reset(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.setattr(prompt_commands, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(prompt_commands, "OUTPUT_DIR", tmp_path / "output")
    parser = build_parser()
    template_path = tmp_path / "template.json"
    variables_path = tmp_path / "variables.json"
    variables_path.write_text(
        json.dumps({"subject": "World"}),
        encoding="utf-8",
    )

    first_revision_id = _save_template(
        parser,
        template_path,
        capsys,
        system_template="System {{ subject }}",
        user_template="Hello {{ subject }}",
    )
    second_revision_id = _save_template(
        parser,
        template_path,
        capsys,
        system_template="Updated {{ subject }}",
        user_template="Hello {{ subject }}",
    )

    rendered = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "render",
            "demo",
            "--stage",
            "outline",
            "--variables",
            str(variables_path),
        ],
    )
    assert rendered["rendered_prompt"]["system_text"] == "Updated World"
    assert rendered["combined_text"] == "Updated World\n\nHello World"

    history = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "history",
            "demo",
            "--stage",
            "outline",
        ],
    )
    assert history["active_prompt_revision_id"] == second_revision_id
    assert len(history["revisions"]) == 2

    compared = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "compare",
            "demo",
            "--stage",
            "outline",
            "--left",
            first_revision_id,
            "--right",
            second_revision_id,
        ],
    )
    assert compared["changed"] is True
    assert "system_template" in compared["field_changes"]

    selected = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "select",
            "demo",
            "--stage",
            "outline",
            "--revision",
            first_revision_id,
        ],
    )
    assert (
        selected["selection"]["prompt_revision_id"]
        == first_revision_id
    )

    restored = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "restore",
            "demo",
            "--stage",
            "outline",
            "--revision",
            second_revision_id,
        ],
    )
    restored_id = restored["active_prompt_revision_id"]
    assert restored_id not in {first_revision_id, second_revision_id}

    reset = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "reset",
            "demo",
            "--stage",
            "outline",
        ],
    )
    assert (
        reset["active_template"]["prompt_revision_id"]
        == "default_outline_v2"
    )


def test_prompt_cli_supports_global_scope_without_topic(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.setattr(prompt_commands, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(prompt_commands, "OUTPUT_DIR", tmp_path / "output")
    template_path = tmp_path / "global.json"
    _write_template(
        template_path,
        system_template="Global {{ subject }}",
        user_template="Hello {{ subject }}",
    )

    result = _run_json_command(
        build_parser(),
        capsys,
        [
            "prompt",
            "save",
            "--scope",
            "global",
            "--stage",
            "outline",
            "--file",
            str(template_path),
        ],
    )

    assert result["revision"]["scope"] == "global"
    assert result["revision"]["topic_id"] is None
    assert result["selection"]["scope"] == "global"


def _save_template(
    parser,
    template_path,
    capsys,
    *,
    system_template: str,
    user_template: str,
) -> str:
    _write_template(
        template_path,
        system_template=system_template,
        user_template=user_template,
    )
    result = _run_json_command(
        parser,
        capsys,
        [
            "prompt",
            "save",
            "demo",
            "--stage",
            "outline",
            "--file",
            str(template_path),
        ],
    )
    return result["revision"]["prompt_revision_id"]


def _write_template(
    path,
    *,
    system_template: str,
    user_template: str,
) -> None:
    path.write_text(
        json.dumps(
            {
                "name": "CLI prompt",
                "description": "CLI test template.",
                "system_template": system_template,
                "user_template": user_template,
                "variable_schema": {
                    "subject": {
                        "type": "string",
                        "required": True,
                    }
                },
            }
        ),
        encoding="utf-8",
    )


def _run_json_command(parser, capsys, arguments):
    result = dispatcher.handle_command(parser.parse_args(arguments))

    assert result == 0
    return json.loads(capsys.readouterr().out)
