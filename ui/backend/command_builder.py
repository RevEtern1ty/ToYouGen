"""Build CLI argument lists for browser actions that use the batch pipeline."""

from __future__ import annotations

import sys

from ui.backend.validation import (
    DELETE_TARGETS,
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
    ValidationError,
    validate_action,
    validate_artifact_path,
    validate_delete_step,
    validate_delete_target,
    validate_mode,
    validate_product,
    validate_topic_name,
)


def base_command() -> list[str]:
    return [sys.executable, "-m", "cli.main"]


def build_topic_command(action: str, topic: str | None = None, overwrite: bool = False) -> list[str]:
    action = validate_action(action, TOPIC_ACTIONS)
    command = [*base_command(), action]

    if action != "list":
        command.append(validate_topic_name(topic or ""))

    if action == "init" and overwrite:
        command.append("--overwrite")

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


def build_delete_command(
    target: str,
    topic: str,
    *,
    artifact_path: str | None = None,
    step: str | None = None,
    yes: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> list[str]:
    target = validate_delete_target(target)
    topic = validate_topic_name(topic)
    command = [*base_command(), "delete", target, topic]

    if target in {"topic", "data", "output"}:
        if not yes and not dry_run:
            raise ValidationError(f"Delete {target} requires confirmation.")
        if yes:
            command.append("--yes")

    if target == "artifact":
        command.extend(["--path", validate_artifact_path(artifact_path or "")])

    if target == "step":
        command.extend(["--step", validate_delete_step(step or "")])

    if force:
        if target not in {"artifact", "step"}:
            raise ValidationError("--force is only supported for artifact and step deletes.")
        command.append("--force")

    if dry_run:
        if target not in DELETE_TARGETS:
            raise ValidationError("Unsupported dry-run delete target.")
        command.append("--dry-run")

    return command
