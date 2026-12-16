"""Construct CLI commands for actions in the desktop interface."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from core.pipeline.artifacts.artifacts import ALL_ARTIFACT_KEYS
from core.pipeline.registry.step_registry import (
    pipeline_producer_step_names,
    supported_pipeline_products,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT

PRODUCTS = supported_pipeline_products()
STEPS = pipeline_producer_step_names()
ARTIFACTS = tuple(ALL_ARTIFACT_KEYS)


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
    return CliCommand(
        [
            *base_command(),
            "delete",
            "topic",
            require_value(topic, "Topic"),
            "--yes",
        ]
    )


def topic_list() -> CliCommand:
    return CliCommand([*base_command(), "list"])


def environment_doctor() -> CliCommand:
    return CliCommand([*base_command(), "doctor"])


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
    artifact = require_choice(artifact, ARTIFACTS, "Artifact")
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
    artifact = require_choice(artifact, ARTIFACTS, "Artifact")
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


def update_step(
    topic: str,
    step: str,
    product: str = DEFAULT_PRODUCT,
) -> CliCommand:
    step = require_choice(step, STEPS, "Step")
    product = require_choice(product, PRODUCTS, "Product")
    return CliCommand(
        [
            *base_command(),
            "update",
            require_value(topic, "Topic"),
            "--step",
            step,
            "--mock",
            "--product",
            product,
        ]
    )


def update_file(
    topic: str,
    file_name: str,
    product: str = DEFAULT_PRODUCT,
) -> CliCommand:
    product = require_choice(product, PRODUCTS, "Product")
    return CliCommand(
        [
            *base_command(),
            "update-file",
            require_value(topic, "Topic"),
            "--file",
            require_value(file_name, "File"),
            "--mock",
            "--product",
            product,
        ]
    )
