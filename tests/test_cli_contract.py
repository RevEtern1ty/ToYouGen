import shlex

import pytest

from cli.parser import build_parser


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            'init demo_topic --title "Demo Topic" --status approved',
            {"command": "init", "topic": "demo_topic", "status": "approved"},
        ),
        ("list", {"command": "list"}),
        ("doctor", {"command": "doctor"}),
        (
            "doctor --json --strict",
            {"command": "doctor", "json": True, "strict": True},
        ),
        (
            "set-status demo_topic approved",
            {"command": "set-status", "topic": "demo_topic", "status": "approved"},
        ),
        (
            "run napoleon --mock",
            {"command": "run", "topic": "napoleon", "mock": True, "product": "text"},
        ),
        (
            "run chernobyl --mock --product etsy",
            {"command": "run", "topic": "chernobyl", "mock": True, "product": "etsy"},
        ),
        (
            "run real_topic --product text --dry-run",
            {"command": "run", "topic": "real_topic", "dry_run": True},
        ),
        (
            "prompt get demo --stage outline",
            {"command": "prompt", "prompt_cmd": "get", "topic": "demo", "stage": "outline"},
        ),
        (
            "prompt render demo --stage scene_script --vars-file vars.json",
            {"command": "prompt", "prompt_cmd": "render", "stage": "scene_script"},
        ),
        (
            "prompt set demo --stage outline --file prompt.json",
            {"command": "prompt", "prompt_cmd": "set", "file": "prompt.json"},
        ),
        (
            "prompt history demo --stage scenes",
            {"command": "prompt", "prompt_cmd": "history", "stage": "scenes"},
        ),
        (
            "prompt restore demo --stage outline --revision pr_001",
            {"command": "prompt", "prompt_cmd": "restore", "revision": "pr_001"},
        ),
        (
            "artifact revisions demo --kind outline",
            {"command": "artifact", "artifact_cmd": "revisions", "kind": "outline"},
        ),
        (
            "artifact tree --product all --json",
            {"command": "artifact", "artifact_cmd": "tree", "product": "all", "json": True},
        ),
        (
            "artifact current demo --json",
            {"command": "artifact", "artifact_cmd": "current", "topic": "demo", "json": True},
        ),
        (
            "artifact stale demo --product text",
            {"command": "artifact", "artifact_cmd": "stale", "topic": "demo", "product": "text"},
        ),
        (
            "artifact compare demo --kind outline --left rev_001 --right rev_002",
            {"command": "artifact", "artifact_cmd": "compare", "left": "rev_001"},
        ),
        (
            "artifact draft save demo --kind outline --file edit.json --base-revision rev_001 --base-sha abc",
            {"command": "artifact", "artifact_cmd": "draft", "draft_cmd": "save"},
        ),
        (
            "artifact approve demo --kind scene_script --item-id scene_004 --target revision --id rev_001",
            {"command": "artifact", "artifact_cmd": "approve", "item_id": "scene_004"},
        ),
        (
            "artifact restore demo --kind final_script --revision rev_001",
            {"command": "artifact", "artifact_cmd": "restore", "kind": "final_script"},
        ),
        (
            "regenerate scene demo --scene-id scene_004 --mock",
            {"command": "regenerate", "regenerate_cmd": "scene", "scene_id": "scene_004"},
        ),
        (
            "regenerate scene-script demo --scene-id scene_004 --mock",
            {"command": "regenerate", "regenerate_cmd": "scene-script", "scene_id": "scene_004"},
        ),
        (
            "export final-script demo --format txt",
            {"command": "export", "export_cmd": "final-script", "format": "txt"},
        ),
        (
            "quality report demo --json --strict",
            {"command": "quality", "quality_cmd": "report", "topic": "demo", "json": True, "strict": True},
        ),
    ],
)
def test_documented_cli_commands_match_parser_contract(command, expected):
    args = build_parser().parse_args(shlex.split(command))

    for name, value in expected.items():
        assert getattr(args, name) == value


@pytest.mark.parametrize("legacy_args", [["--list"], ["demo_topic", "--mock"]])
def test_removed_legacy_cli_forms_are_rejected(legacy_args):
    with pytest.raises(SystemExit):
        build_parser().parse_args(legacy_args)


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("run demo", None),
        ("run demo --fail-fast", True),
        ("run demo --no-fail-fast", False),
        ("update demo --step fact_check", None),
        ("update demo --step fact_check --fail-fast", True),
        ("update demo --step fact_check --no-fail-fast", False),
    ],
)
def test_fail_fast_cli_override_is_tristate(command, expected):
    args = build_parser().parse_args(shlex.split(command))

    assert args.fail_fast is expected
