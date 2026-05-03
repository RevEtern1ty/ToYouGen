from __future__ import annotations

import sys
from dataclasses import dataclass


PRODUCTS = ("video", "etsy", "all")
STEPS = (
    "fact_check",
    "generate_text",
    "tts_generate",
    "generate_images",
    "generate_video",
    "generate_shorts",
    "generate_metadata",
    "generate_markdown",
    "generate_pdf",
)


@dataclass(frozen=True)
class CliCommand:
    args: list[str]

    @property
    def display(self) -> str:
        return " ".join(quote(part) for part in self.args)


def quote(value: str) -> str:
    return f'"{value}"' if " " in value else value


def base_command() -> list[str]:
    return [sys.executable, "-m", "cli.main"]


def require_value(value: str, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label} is required.")
    return normalized


def require_choice(value: str, choices: tuple[str, ...], label: str) -> str:
    normalized = require_value(value, label)
    if normalized not in choices:
        raise ValueError(f"{label} must be one of: {', '.join(choices)}.")
    return normalized


def topic_init(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "init", require_value(topic, "Topic")])


def topic_delete(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "delete", require_value(topic, "Topic")])


def topic_list() -> CliCommand:
    return CliCommand([*base_command(), "list"])


def topic_status(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "status", require_value(topic, "Topic")])


def topic_health(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "health", require_value(topic, "Topic")])


def run_mock(topic: str, product: str) -> CliCommand:
    return run_command(topic=topic, product=product, flags=["--mock"])


def run_dry(topic: str, product: str) -> CliCommand:
    return run_command(topic=topic, product=product, flags=["--dry-run", "--mock"])


def run_resume_auto(topic: str, product: str) -> CliCommand:
    return run_command(topic=topic, product=product, flags=["--resume-from", "auto", "--mock"])


def run_command(topic: str, product: str, flags: list[str]) -> CliCommand:
    product = require_choice(product, PRODUCTS, "Product")
    return CliCommand(
        [
            *base_command(),
            "run",
            require_value(topic, "Topic"),
            *flags,
            "--product",
            product,
        ]
    )


def clean_step(topic: str, step: str) -> CliCommand:
    step = require_choice(step, STEPS, "Step")
    return CliCommand([*base_command(), "clean", require_value(topic, "Topic"), "--step", step])


def clean_all(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "clean", require_value(topic, "Topic"), "--all"])


def lock_step(topic: str, step: str) -> CliCommand:
    step = require_choice(step, STEPS, "Step")
    return CliCommand([*base_command(), "lock", require_value(topic, "Topic"), "--step", step])


def unlock_step(topic: str, step: str) -> CliCommand:
    step = require_choice(step, STEPS, "Step")
    return CliCommand([*base_command(), "unlock", require_value(topic, "Topic"), "--step", step])


def lock_artifact(topic: str, artifact: str) -> CliCommand:
    return CliCommand(
        [
            *base_command(),
            "lock",
            require_value(topic, "Topic"),
            "--artifact",
            require_value(artifact, "Artifact"),
        ]
    )


def unlock_artifact(topic: str, artifact: str) -> CliCommand:
    return CliCommand(
        [
            *base_command(),
            "unlock",
            require_value(topic, "Topic"),
            "--artifact",
            require_value(artifact, "Artifact"),
        ]
    )


def show_locks(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "locks", require_value(topic, "Topic")])


def show_config(topic: str) -> CliCommand:
    return CliCommand([*base_command(), "config", require_value(topic, "Topic")])


def update_step(topic: str, step: str) -> CliCommand:
    step = require_choice(step, STEPS, "Step")
    return CliCommand([*base_command(), "update", require_value(topic, "Topic"), "--step", step, "--mock"])


def update_file(topic: str, file_name: str) -> CliCommand:
    return CliCommand(
        [
            *base_command(),
            "update-file",
            require_value(topic, "Topic"),
            "--file",
            require_value(file_name, "File"),
            "--mock",
        ]
    )
