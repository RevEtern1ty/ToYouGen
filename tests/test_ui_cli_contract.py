import pytest

from cli.parser import build_parser
from ui.backend.command_builder import (
    build_artifact_command,
    build_config_command,
    build_delete_command,
    build_diagnostic_command,
    build_export_package_command,
    build_job_command,
    build_maintenance_command,
    build_prompt_command,
    build_queue_command,
    build_quality_command,
    build_regenerate_command,
    build_run_command,
    build_topic_command,
    build_topic_package_command,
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
        (
            build_run_command(
                "demo",
                "mock",
                "text",
                from_step="generate_outline",
                until_step="assemble_script",
            ),
            "run",
        ),
        (build_artifact_command("tree", product="text", json_output=True), "artifact"),
        (build_artifact_command("current", "demo", product="text", json_output=True), "artifact"),
        (build_artifact_command("stale", "demo", product="text", json_output=True), "artifact"),
        (
            build_artifact_command(
                "thumbnail",
                "demo",
                file_path="data/demo/thumbnail.png",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "import",
                "demo",
                artifact_key="script_path",
                state="draft",
                file_path="data/demo/source.txt",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "approve",
                "demo",
                artifact_key="script_path",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "diff",
                "demo",
                artifact_key="script_path",
                from_source="legacy",
                to_source="approved",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "publish",
                "demo",
                artifact_key="script_path",
                state="approved",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "history",
                "demo",
                artifact_key="script_path",
                json_output=True,
            ),
            "artifact",
        ),
        (
            build_artifact_command(
                "restore",
                "demo",
                artifact_key="script_path",
                revision_id="20260705T101010000000Z_import_draft_abcd1234",
                state="approved",
                json_output=True,
            ),
            "artifact",
        ),
        (build_config_command("get", "demo", json_output=True), "config"),
        (build_config_command("validate", "demo", json_output=True), "config"),
        (
            build_prompt_command(
                "import",
                "demo",
                "outline",
                file_path="output/.ui_inputs/demo/prompt.txt",
                json_output=True,
            ),
            "prompt",
        ),
        (
            build_prompt_command("history", "demo", "outline", json_output=True),
            "prompt",
        ),
        (
            build_prompt_command(
                "export",
                "demo",
                "outline",
                file_path="output/prompts/demo_outline.txt",
                json_output=True,
            ),
            "prompt",
        ),
        (
            build_prompt_command("validate", "demo", "outline", json_output=True),
            "prompt",
        ),
        (
            build_prompt_command("diff", "demo", "outline", json_output=True),
            "prompt",
        ),
        (
            build_prompt_command(
                "restore",
                "demo",
                "outline",
                revision_id="20260705T101010000000Z_import_abcd1234",
                json_output=True,
            ),
            "prompt",
        ),
        (
            build_topic_package_command(
                "export",
                topic="demo",
                file_path="output/packages/demo.zip",
                include_output=True,
                json_output=True,
            ),
            "topic",
        ),
        (
            build_topic_package_command(
                "restore",
                file_path="output/packages/demo.zip",
                topic="demo",
                yes=True,
                json_output=True,
            ),
            "topic",
        ),
        (
            build_export_package_command(
                "demo",
                directory="output/exports/demo",
                profile="youtube",
                allow_missing=True,
                yes=True,
                json_output=True,
            ),
            "export",
        ),
        (
            build_export_package_command(
                "demo",
                package_action="readiness",
                profile="youtube",
                allow_missing=True,
                json_output=True,
            ),
            "export",
        ),
        (build_job_command("list", limit=5, json_output=True), "job"),
        (
            build_job_command(
                "logs",
                job_id="job-20260712101010-abcdef123456",
                stream="stderr",
                tail=20,
                json_output=True,
            ),
            "job",
        ),
        (
            build_job_command(
                "retry",
                job_id="job-20260712101010-abcdef123456",
                yes=True,
                json_output=True,
            ),
            "job",
        ),
        (
            build_config_command(
                "set",
                "demo",
                key="pipeline.fail_fast",
                value="false",
                json_output=True,
            ),
            "config",
        ),
        (build_maintenance_command("clean_step", "demo", step="generate_outline"), "clean"),
        (
            build_maintenance_command(
                "update_step",
                "demo",
                step="generate_outline",
                product="text",
            ),
            "update",
        ),
        (
            build_maintenance_command(
                "update_file",
                "demo",
                artifact_key="script_path",
                product="text",
            ),
            "update-file",
        ),
        (
            build_maintenance_command(
                "lock_artifact",
                "demo",
                artifact_key="script_path",
            ),
            "lock",
        ),
        (build_maintenance_command("locks", "demo"), "locks"),
        (build_queue_command("add", topic="demo"), "queue"),
        (build_queue_command("run", product="text"), "queue"),
        (build_diagnostic_command("doctor", json_output=True), "doctor"),
        (
            build_diagnostic_command("inspect", topic="demo", product="text"),
            "inspect",
        ),
        (build_quality_command("report", "demo", json_output=True, strict=True), "quality"),
        (
            build_regenerate_command(
                "downstream",
                "demo",
                "script_path",
                product="text",
                plan=True,
                json_output=True,
            ),
            "regenerate",
        ),
        (build_delete_command("topic", "demo", yes=True), "delete"),
        (build_delete_command("step", "demo", step="generate_outline"), "delete"),
    ],
)
def test_browser_builder_commands_parse_with_cli(command, expected_action):
    args = build_parser().parse_args(command[3:])

    assert args.command == expected_action
