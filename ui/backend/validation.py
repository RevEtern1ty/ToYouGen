from __future__ import annotations

import re

from core.pipeline.artifacts.artifacts import ALL_ARTIFACT_KEYS
from core.pipeline.registry.step_registry import (
    pipeline_step_names,
    pipeline_producer_step_names,
    supported_pipeline_products,
)
from core.service.editable_artifact_service import (
    DIFF_SOURCES,
    EDITABLE_ARTIFACT_KEYS,
    EDITABLE_STATES,
)
from core.service.export_package_service import EXPORT_PROFILES as SUPPORTED_EXPORT_PROFILES
from core.service.prompt_template_service import SUPPORTED_PROMPT_PURPOSES


RUN_MODE_FLAGS = {
    "dry-run": ["--dry-run", "--mock"],
    "mock": ["--mock"],
    "resume-auto": ["--resume-from", "auto", "--mock"],
}
PRODUCTS = supported_pipeline_products()
RUN_STEPS = pipeline_step_names()
TOPIC_ACTIONS = ("list", "init", "status", "health", "config")
TOPIC_PACKAGE_ACTIONS = ("export", "backup", "import", "restore")
EXPORT_PACKAGE_PROFILES = tuple(SUPPORTED_EXPORT_PROFILES)
ARTIFACT_ACTIONS = (
    "tree",
    "current",
    "stale",
    "thumbnail",
    "import",
    "approve",
    "diff",
    "publish",
    "history",
    "restore",
)
QUALITY_ACTIONS = ("report",)
CONFIG_ACTIONS = ("get", "validate", "set")
PROMPT_ACTIONS = ("import", "export", "history", "restore", "validate", "diff")
PROMPT_PURPOSES = tuple(SUPPORTED_PROMPT_PURPOSES)
REGENERATE_ACTIONS = ("downstream",)
JOB_ACTIONS = ("list", "status", "logs", "cancel", "retry")
JOB_STREAMS = ("all", "stdout", "stderr")
QUEUE_ACTIONS = ("add", "list", "run", "clear")
DIAGNOSTIC_ACTIONS = ("doctor", "inspect")
MAINTENANCE_ACTIONS = (
    "clean_step",
    "clean_all",
    "update_step",
    "update_file",
    "lock_step",
    "unlock_step",
    "lock_artifact",
    "unlock_artifact",
    "locks",
)
ARTIFACT_KEYS = tuple(ALL_ARTIFACT_KEYS)
EDITABLE_KEYS = tuple(EDITABLE_ARTIFACT_KEYS)
DELETE_TARGETS = ("topic", "data", "output", "artifact", "step", "locks", "result")
DELETE_STEPS = pipeline_producer_step_names()
TOPIC_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
REVISION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
JOB_ID_PATTERN = re.compile(r"^job-[A-Za-z0-9_-]+$")
DRIVE_PATTERN = re.compile(r"^[A-Za-z]:")


class ValidationError(ValueError):
    pass


def validate_topic_name(value: str) -> str:
    topic = require_value(value, "Topic")
    if not TOPIC_NAME_PATTERN.fullmatch(topic):
        raise ValidationError("Topic may contain only letters, digits, underscore, and hyphen.")
    return topic


def validate_optional_topic_name(value: str | None) -> str | None:
    if value is None or not str(value).strip():
        return None
    return validate_topic_name(str(value))


def validate_topic_package_action(value: str) -> str:
    return require_choice(value, TOPIC_PACKAGE_ACTIONS, "Topic package action")


def validate_export_package_profile(value: str) -> str:
    return require_choice(value, EXPORT_PACKAGE_PROFILES, "Export package profile")


def validate_product(value: str | None) -> str:
    return require_choice(value or "", PRODUCTS, "Product")


def validate_artifact_action(value: str) -> str:
    return require_choice(value, ARTIFACT_ACTIONS, "Artifact action")


def validate_artifact_key(value: str) -> str:
    return require_choice(value, ARTIFACT_KEYS, "Artifact key")


def validate_editable_artifact_key(value: str) -> str:
    return require_choice(value, EDITABLE_KEYS, "Editable artifact key")


def validate_editable_state(value: str) -> str:
    return require_choice(value, EDITABLE_STATES, "Editable state")


def validate_diff_source(value: str) -> str:
    return require_choice(value, DIFF_SOURCES, "Artifact source")


def validate_revision_id(value: str) -> str:
    revision_id = require_value(value, "Revision id")
    if not REVISION_ID_PATTERN.fullmatch(revision_id):
        raise ValidationError("Revision id contains unsupported characters.")
    return revision_id


def validate_workspace_relative_path(value: str) -> str:
    path = require_value(value, "File path")
    normalized = path.replace("\\", "/")

    if path.startswith(("/", "\\")) or normalized.startswith("/"):
        raise ValidationError("File path must be relative.")
    if DRIVE_PATTERN.match(path):
        raise ValidationError("File path must not include a drive letter.")

    parts = [part for part in normalized.split("/") if part]
    if not parts:
        raise ValidationError("File path is required.")
    if any(part == ".." for part in parts):
        raise ValidationError("File path must not contain '..'.")

    return "/".join(parts)


def validate_quality_action(value: str) -> str:
    return require_choice(value, QUALITY_ACTIONS, "Quality action")


def validate_config_action(value: str) -> str:
    return require_choice(value, CONFIG_ACTIONS, "Config action")


def validate_prompt_action(value: str) -> str:
    return require_choice(value, PROMPT_ACTIONS, "Prompt action")


def validate_prompt_purpose(value: str) -> str:
    return require_choice(value, PROMPT_PURPOSES, "Prompt purpose")


def validate_job_action(value: str) -> str:
    return require_choice(value, JOB_ACTIONS, "Job action")


def validate_queue_action(value: str) -> str:
    return require_choice(value, QUEUE_ACTIONS, "Queue action")


def validate_diagnostic_action(value: str) -> str:
    return require_choice(value, DIAGNOSTIC_ACTIONS, "Diagnostic action")


def validate_job_id(value: str) -> str:
    job_id = require_value(value, "Job id")
    if not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValidationError("Job id contains unsupported characters.")
    return job_id


def validate_job_stream(value: str) -> str:
    return require_choice(value, JOB_STREAMS, "Job stream")


def validate_job_limit(value: int | str | None) -> int:
    if value is None or value == "":
        return 20
    try:
        limit = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Job limit must be an integer.") from exc
    if limit < 1 or limit > 200:
        raise ValidationError("Job limit must be between 1 and 200.")
    return limit


def validate_job_tail(value: int | str | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        tail = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Job tail must be an integer.") from exc
    if tail < 0 or tail > 10000:
        raise ValidationError("Job tail must be between 0 and 10000.")
    return tail


def validate_maintenance_action(value: str) -> str:
    return require_choice(value, MAINTENANCE_ACTIONS, "Maintenance action")


def validate_pipeline_step(value: str) -> str:
    return require_choice(value, RUN_STEPS, "Pipeline step")


def validate_config_key(value: str) -> str:
    key = require_value(value, "Config key")
    if key.startswith(".") or key.endswith(".") or ".." in key:
        raise ValidationError("Config key must use dot notation.")
    parts = key.split(".")
    if not all(part.replace("_", "").isalnum() for part in parts):
        raise ValidationError("Config key contains unsupported characters.")
    return key


def validate_config_value(value: str) -> str:
    return require_value(value, "Config value")


def validate_regenerate_action(value: str) -> str:
    return require_choice(value, REGENERATE_ACTIONS, "Regenerate action")


def validate_delete_target(value: str) -> str:
    return require_choice(value, DELETE_TARGETS, "Delete target")


def validate_delete_step(value: str) -> str:
    return require_choice(value, DELETE_STEPS, "Step")


def validate_artifact_path(value: str) -> str:
    path = require_value(value, "Artifact path")
    normalized = path.replace("\\", "/")

    if path.startswith(("/", "\\")):
        raise ValidationError("Artifact path must be relative.")

    if DRIVE_PATTERN.match(path):
        raise ValidationError("Artifact path must not include a drive letter.")

    if normalized.startswith("/"):
        raise ValidationError("Artifact path must be relative.")

    parts = [part for part in normalized.split("/") if part]
    if not parts:
        raise ValidationError("Artifact path is required.")

    if any(part == ".." for part in parts):
        raise ValidationError("Artifact path must not contain '..'.")

    return "/".join(parts)


def validate_mode(value: str) -> str:
    normalized = require_value(value, "Mode")
    if normalized not in RUN_MODE_FLAGS:
        raise ValidationError("Only safe dry-run, mock, and resume-auto modes are enabled.")
    return normalized


def validate_optional_run_step(value: str | None, label: str) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized:
        return None
    return require_choice(normalized, RUN_STEPS, label)


def validate_run_step_range(
    from_step: str | None,
    until_step: str | None,
) -> tuple[str | None, str | None]:
    from_step = validate_optional_run_step(from_step, "From step")
    until_step = validate_optional_run_step(until_step, "Until step")

    if from_step and until_step and RUN_STEPS.index(until_step) < RUN_STEPS.index(from_step):
        raise ValidationError("Until step must be the same as or after from step.")

    return from_step, until_step


def validate_action(value: str, choices: tuple[str, ...]) -> str:
    return require_choice(value, choices, "Action")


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
