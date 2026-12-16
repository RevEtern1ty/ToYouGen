"""Exercise CLI parser defaults, command choices and rejected arguments."""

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
