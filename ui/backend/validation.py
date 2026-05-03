from __future__ import annotations

import re


RUN_MODE_FLAGS = {
    "dry-run": ["--dry-run", "--mock"],
    "mock": ["--mock"],
    "resume-auto": ["--resume-from", "auto", "--mock"],
}
PRODUCTS = ("video", "etsy", "all")
TOPIC_ACTIONS = ("list", "init", "delete", "status", "health", "config")
CLEAN_ACTIONS = ("clean-step", "clean-all")
CLEAN_STEPS = (
    "fact_check",
    "generate_text",
    "validate_script",
    "fact_check_script",
    "tts_generate",
    "generate_images",
    "generate_video",
    "generate_shorts",
    "generate_metadata",
    "generate_markdown",
    "generate_pdf",
)
TOPIC_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class ValidationError(ValueError):
    pass


def validate_topic_name(value: str) -> str:
    topic = require_value(value, "Topic")
    if not TOPIC_NAME_PATTERN.fullmatch(topic):
        raise ValidationError("Topic may contain only letters, digits, underscore, and hyphen.")
    return topic


def validate_product(value: str | None) -> str:
    return require_choice(value or "", PRODUCTS, "Product")


def validate_mode(value: str) -> str:
    normalized = require_value(value, "Mode")
    if normalized not in RUN_MODE_FLAGS:
        raise ValidationError("Only safe dry-run, mock, and resume-auto modes are enabled.")
    return normalized


def validate_action(value: str, choices: tuple[str, ...]) -> str:
    return require_choice(value, choices, "Action")


def validate_clean_step(value: str | None) -> str:
    return require_choice(value or "", CLEAN_STEPS, "Step")


def require_value(value: str, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValidationError(f"{label} is required.")
    return normalized


def require_choice(value: str, choices: tuple[str, ...], label: str) -> str:
    normalized = require_value(value, label)
    if normalized not in choices:
        raise ValidationError(f"{label} must be one of: {', '.join(choices)}.")
    return normalized
