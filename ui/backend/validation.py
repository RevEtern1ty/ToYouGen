from __future__ import annotations

import re


RUN_MODE_FLAGS = {
    "dry-run": ["--dry-run"],
    "mock": ["--mock"],
}
PRODUCTS = ("video", "etsy", "all")
TOPIC_ACTIONS = ("list", "init", "delete", "status", "health", "config")
RESUME_FROM_VALUES = ("auto",)
TOPIC_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")


class ValidationError(ValueError):
    pass


def validate_topic_name(value: str) -> str:
    topic = require_value(value, "Topic")
    if not TOPIC_NAME_PATTERN.fullmatch(topic):
        raise ValidationError("Topic may contain only letters, digits, underscore, and hyphen.")
    return topic


def validate_product(value: str | None) -> str | None:
    if value is None:
        return None
    return require_choice(value, PRODUCTS, "Product")


def validate_mode(value: str) -> str:
    normalized = require_value(value, "Mode")
    if normalized not in RUN_MODE_FLAGS:
        raise ValidationError("Only dry-run and mock modes are enabled in this UI prototype.")
    return normalized


def validate_action(value: str, choices: tuple[str, ...]) -> str:
    return require_choice(value, choices, "Action")


def validate_resume_from(value: str | None) -> str | None:
    if value is None:
        return None
    return require_choice(value, RESUME_FROM_VALUES, "Resume")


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
