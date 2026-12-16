"""Describe the operations and choices available to browser clients."""

from __future__ import annotations

from ui.backend.validation import (
    DELETE_STEPS,
    DELETE_TARGETS,
    PRODUCTS,
    RUN_MODE_FLAGS,
    TOPIC_ACTIONS,
)


def build_ui_contract() -> dict[str, list[str]]:
    return {
        "products": list(PRODUCTS),
        "run_modes": list(RUN_MODE_FLAGS),
        "topic_actions": list(TOPIC_ACTIONS),
        "delete_targets": list(DELETE_TARGETS),
        "delete_steps": list(DELETE_STEPS),
    }
