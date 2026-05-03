from __future__ import annotations

import sys

from ui.backend.validation import (
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
    validate_action,
    validate_mode,
    validate_product,
    validate_resume_from,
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
    product: str | None = None,
    resume_from: str | None = None,
) -> list[str]:
    mode = validate_mode(mode)
    command = [*base_command(), "run", validate_topic_name(topic), *RUN_MODE_FLAGS[mode]]

    resume_from = validate_resume_from(resume_from)
    if resume_from:
        command.extend(["--resume-from", resume_from])

    product = validate_product(product)
    if product:
        command.extend(["--product", product])

    return command


def build_config_command(topic: str) -> list[str]:
    return [*base_command(), "config", validate_topic_name(topic)]
