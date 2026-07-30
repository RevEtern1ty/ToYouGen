from __future__ import annotations

from ui.backend.validation import (
    ARTIFACT_ACTIONS,
    ARTIFACT_KEYS,
    CONFIG_ACTIONS,
    DELETE_STEPS,
    DELETE_TARGETS,
    DIAGNOSTIC_ACTIONS,
    EXPORT_PACKAGE_PROFILES,
    JOB_ACTIONS,
    JOB_STREAMS,
    MAINTENANCE_ACTIONS,
    PRODUCTS,
    PROMPT_ACTIONS,
    PROMPT_PURPOSES,
    QUEUE_ACTIONS,
    QUALITY_ACTIONS,
    REGENERATE_ACTIONS,
    RUN_STEPS,
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
    TOPIC_PACKAGE_ACTIONS,
)


def build_ui_contract() -> dict[str, list[str]]:
    return {
        "products": list(PRODUCTS),
        "run_modes": list(RUN_MODE_FLAGS),
        "run_steps": list(RUN_STEPS),
        "topic_actions": list(TOPIC_ACTIONS),
        "topic_package_actions": list(TOPIC_PACKAGE_ACTIONS),
        "export_package_profiles": list(EXPORT_PACKAGE_PROFILES),
        "job_actions": list(JOB_ACTIONS),
        "job_streams": list(JOB_STREAMS),
        "queue_actions": list(QUEUE_ACTIONS),
        "diagnostic_actions": list(DIAGNOSTIC_ACTIONS),
        "maintenance_actions": list(MAINTENANCE_ACTIONS),
        "delete_targets": list(DELETE_TARGETS),
        "delete_steps": list(DELETE_STEPS),
        "artifact_actions": list(ARTIFACT_ACTIONS),
        "artifact_keys": list(ARTIFACT_KEYS),
        "quality_actions": list(QUALITY_ACTIONS),
        "config_actions": list(CONFIG_ACTIONS),
        "prompt_actions": list(PROMPT_ACTIONS),
        "prompt_purposes": list(PROMPT_PURPOSES),
        "regenerate_actions": list(REGENERATE_ACTIONS),
    }
