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
        "editor_routes": [
            "GET /api/topics",
            "POST /api/topics",
            "GET /api/topics/{topic}",
            "POST /api/topics/{topic}/archive",
            "GET /api/topics/{topic}/workspace",
            "GET /api/topics/{topic}/prompts/{stage}",
            "PUT /api/topics/{topic}/prompts/{stage}",
            "GET /api/topics/{topic}/prompts/{stage}/history",
            "POST /api/topics/{topic}/prompts/{stage}/render",
            "POST /api/topics/{topic}/prompts/{stage}/restore",
            "POST /api/topics/{topic}/regenerate",
            "GET /api/topics/{topic}/quality",
            "POST /api/topics/{topic}/validate",
            "POST /api/topics/{topic}/fact-check",
            "GET /api/topics/{topic}/diagnostics",
            "POST /api/topics/{topic}/export",
            "POST /api/jobs",
            "GET /api/jobs",
            "GET /api/jobs/{job_id}",
            "POST /api/jobs/{job_id}/cancel",
            "GET /api/topics/{topic}/artifacts/{kind}/revisions",
            "GET /api/topics/{topic}/artifacts/{kind}/compare",
            "GET /api/topics/{topic}/artifacts/{kind}/draft",
            "PUT /api/topics/{topic}/artifacts/{kind}/draft",
            "POST /api/topics/{topic}/artifacts/{kind}/approve",
            "POST /api/topics/{topic}/artifacts/{kind}/restore",
            "POST /api/topics/{topic}/artifacts/scenes/reorder",
        ],
    }
