from __future__ import annotations

from copy import deepcopy
from typing import Any


_STRING = {"type": "string"}
_NON_EMPTY_STRING = {"type": "string", "minLength": 1}
_NON_NEGATIVE_INTEGER = {"type": "integer", "minimum": 0}

OUTLINE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "topic",
        "title",
        "language",
        "target_duration_sec",
        "style",
        "sections",
    ],
    "properties": {
        "topic": _NON_EMPTY_STRING,
        "title": _NON_EMPTY_STRING,
        "language": _NON_EMPTY_STRING,
        "target_duration_sec": {"type": "integer", "minimum": 1},
        "style": _NON_EMPTY_STRING,
        "sections": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "id",
                    "title",
                    "purpose",
                    "key_points",
                    "estimated_duration_sec",
                ],
                "properties": {
                    "id": _NON_EMPTY_STRING,
                    "title": _NON_EMPTY_STRING,
                    "purpose": _NON_EMPTY_STRING,
                    "key_points": {
                        "type": "array",
                        "items": _STRING,
                    },
                    "estimated_duration_sec": {
                        "type": "integer",
                        "minimum": 1,
                    },
                },
            },
        },
    },
}

SCENE_PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["topic", "scenes"],
    "properties": {
        "topic": _NON_EMPTY_STRING,
        "scenes": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "id",
                    "section_id",
                    "order",
                    "title",
                    "narration_goal",
                    "narration",
                    "duration_sec_estimate",
                    "visual_summary",
                    "mood",
                    "image_count",
                    "fact_claim_ids",
                    "status",
                ],
                "properties": {
                    "id": _NON_EMPTY_STRING,
                    "section_id": _NON_EMPTY_STRING,
                    "order": {"type": "integer", "minimum": 1},
                    "title": _NON_EMPTY_STRING,
                    "narration_goal": _NON_EMPTY_STRING,
                    "narration": _STRING,
                    "duration_sec_estimate": {
                        "type": "integer",
                        "minimum": 1,
                    },
                    "visual_summary": _NON_EMPTY_STRING,
                    "mood": _NON_EMPTY_STRING,
                    "image_count": _NON_NEGATIVE_INTEGER,
                    "fact_claim_ids": {
                        "type": "array",
                        "items": _STRING,
                    },
                    "status": _NON_EMPTY_STRING,
                },
            },
        },
    },
}

SCENE_SCRIPT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "id",
        "title",
        "narration",
        "word_count",
        "estimated_duration_sec",
        "status",
    ],
    "properties": {
        "id": _NON_EMPTY_STRING,
        "title": _NON_EMPTY_STRING,
        "narration": _NON_EMPTY_STRING,
        "word_count": _NON_NEGATIVE_INTEGER,
        "estimated_duration_sec": {"type": "integer", "minimum": 1},
        "status": _NON_EMPTY_STRING,
    },
}


def response_schema_for(purpose: str) -> dict[str, Any] | None:
    schemas = {
        "outline": OUTLINE_SCHEMA,
        "scene_plan": SCENE_PLAN_SCHEMA,
        "scene_script": SCENE_SCRIPT_SCHEMA,
    }
    schema = schemas.get(purpose)
    return deepcopy(schema) if schema is not None else None
