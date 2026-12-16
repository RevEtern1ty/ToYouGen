"""Check that UI command builders emit valid CLI argument lists."""

import pytest

from cli.parser import build_parser
from ui.backend.command_builder import (
    build_delete_command,
    build_run_command,
    build_topic_command,
)
from ui.core import command_builder as desktop


@pytest.mark.parametrize(
    ("command", "expected_action"),
    [
        (desktop.topic_init("demo"), "init"),
        (desktop.topic_delete("demo"), "delete"),
        (desktop.topic_list(), "list"),
        (desktop.topic_status("demo"), "status"),
        (desktop.topic_health("demo"), "health"),
        (desktop.environment_doctor(), "doctor"),
        (desktop.run_mock("demo", "text"), "run"),
        (desktop.run_dry("demo", "text"), "run"),
        (desktop.run_resume_auto("demo", "text"), "run"),
        (desktop.clean_step("demo", "generate_outline"), "clean"),
        (desktop.clean_all("demo"), "clean"),
        (desktop.lock_step("demo", "generate_outline"), "lock"),
        (desktop.unlock_step("demo", "generate_outline"), "unlock"),
        (desktop.lock_artifact("demo", "script_path"), "lock"),
        (desktop.unlock_artifact("demo", "script_path"), "unlock"),
        (desktop.show_locks("demo"), "locks"),
        (desktop.show_config("demo"), "config"),
        (desktop.update_step("demo", "generate_outline"), "update"),
        (desktop.update_file("demo", "script.txt"), "update-file"),
    ],
)
def test_desktop_builder_commands_parse_with_cli(command, expected_action):
    args = build_parser().parse_args(command.args[3:])

    assert args.command == expected_action


@pytest.mark.parametrize(
    ("command", "expected_action"),
    [
        (build_topic_command("list"), "list"),
        (build_topic_command("init", "demo"), "init"),
        (build_topic_command("status", "demo"), "status"),
        (build_topic_command("health", "demo"), "health"),
        (build_topic_command("config", "demo"), "config"),
        (build_run_command("demo", "mock", "text"), "run"),
        (build_delete_command("topic", "demo", yes=True), "delete"),
        (build_delete_command("step", "demo", step="generate_outline"), "delete"),
    ],
)
def test_browser_builder_commands_parse_with_cli(command, expected_action):
    args = build_parser().parse_args(command[3:])

    assert args.command == expected_action
