from __future__ import annotations

import sys

from ui.backend.validation import (
    CLEAN_ACTIONS,
    LOCK_ACTIONS,
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
    UPDATE_ACTIONS,
    validate_action,
    validate_artifact_path,
    validate_clean_step,
    validate_file_path,
    validate_mode,
    validate_product,
    validate_topic_name,
)


def base_command() -> list[str]:
    return [sys.executable, "-m", "cli.main"]


def build_topic_command(action: str, topic: str | None = None) -> list[str]:
    action = validate_action(action, TOPIC_ACTIONS)
    command = [*base_command(), action]

    if action != "list":
        command.append(validate_topic_name(topic or ""))

    return command


def build_run_command(
    topic: str,
    mode: str,
    product: str | None,
) -> list[str]:
    mode = validate_mode(mode)
    command = [*base_command(), "run", validate_topic_name(topic), *RUN_MODE_FLAGS[mode]]
    product = validate_product(product)
    command.extend(["--product", product])
    return command


def build_clean_command(action: str, topic: str, step: str | None = None) -> list[str]:
    action = validate_action(action, CLEAN_ACTIONS)
    command = [*base_command(), "clean", validate_topic_name(topic)]

    if action == "clean-all":
        command.append("--all")
        return command

    command.extend(["--step", validate_clean_step(step)])
    return command


def build_lock_command(
    action: str,
    topic: str,
    step: str | None = None,
    artifact: str | None = None,
) -> list[str]:
    action = validate_action(action, LOCK_ACTIONS)
    cli_action = "unlock" if action.startswith("unlock-") else "lock"
    command = [*base_command(), cli_action, validate_topic_name(topic)]

    if action.endswith("-step"):
        command.extend(["--step", validate_clean_step(step)])
        return command

    command.extend(["--artifact", validate_artifact_path(artifact)])
    return command


def build_update_command(
    action: str,
    topic: str,
    step: str | None = None,
    file_path: str | None = None,
) -> list[str]:
    action = validate_action(action, UPDATE_ACTIONS)
    topic = validate_topic_name(topic)

    if action == "update-step":
        return [*base_command(), "update", topic, "--step", validate_clean_step(step), "--mock"]

    return [*base_command(), "update-file", topic, "--file", validate_file_path(file_path), "--mock"]


def build_config_command(topic: str) -> list[str]:
    return [*base_command(), "config", validate_topic_name(topic)]
