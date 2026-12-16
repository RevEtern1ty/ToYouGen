"""Describe the response shapes expected from a text provider."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


_STRING = {"type": "string"}
_NON_EMPTY_STRING = {"type": "string", "minLength": 1}
_NON_NEGATIVE_INTEGER = {"type": "integer", "minimum": 0}
_POSITIVE_INTEGER = {"type": "integer", "minimum": 1}
_STRING_ARRAY = {"type": "array", "items": _NON_EMPTY_STRING, "minItems": 1}

STORY_PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "audience",
        "core_promise",
        "opening_hook",
        "primary_question",
        "causal_spine",
        "tension_or_uncertainty",
        "evidence_progression",
        "curiosity_gaps",
        "re_hook_points",
        "mini_payoffs",
        "final_payoff",
        "practical_conclusion",
        "callback",
        "optional_cta",
        "strategy_preset",
        "strategy_version",
        "schema_version",
    ],
    "properties": {
        "audience": _NON_EMPTY_STRING,
        "core_promise": _NON_EMPTY_STRING,
        "opening_hook": _NON_EMPTY_STRING,
        "primary_question": _NON_EMPTY_STRING,
        "causal_spine": _STRING_ARRAY,
        "tension_or_uncertainty": _NON_EMPTY_STRING,
        "evidence_progression": _STRING_ARRAY,
        "curiosity_gaps": _STRING_ARRAY,
        "re_hook_points": _STRING_ARRAY,
        "mini_payoffs": _STRING_ARRAY,
        "final_payoff": _NON_EMPTY_STRING,
        "practical_conclusion": _NON_EMPTY_STRING,
        "callback": _NON_EMPTY_STRING,
        "optional_cta": {"type": ["string", "null"]},
        "strategy_preset": _NON_EMPTY_STRING,
        "strategy_version": {"type": "string", "const": "story_strategy_v1"},
        "schema_version": {"type": "integer", "const": 1},
    },
}

STORY_BEAT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "beat_id",
        "function",
        "summary",
        "script_range",
        "visual_intent",
        "expected_duration_sec",
        "evidence_requirement",
        "source_ids",
        "re_hook",
        "payoff",
        "schema_version",
    ],
    "properties": {
        "beat_id": _NON_EMPTY_STRING,
        "function": {
            "type": "string",
            "enum": [
                "orient",
                "hook",
                "question",
                "claim",
                "evidence",
                "demonstration",
                "contradiction",
                "emotion",
                "reset_attention",
                "payoff",
                "conclusion",
            ],
        },
        "summary": _NON_EMPTY_STRING,
        "script_range": _NON_EMPTY_STRING,
        "visual_intent": {
            "type": "string",
            "enum": [
                "EXPLAIN",
                "PROVE",
                "ORIENT",
                "EMOTION",
                "RESET_ATTENTION",
                "COMPARE",
                "TIMELINE",
                "SOURCE_CALLOUT",
                "DATA",
                "TRANSITION",
            ],
        },
        "expected_duration_sec": _POSITIVE_INTEGER,
        "evidence_requirement": _NON_EMPTY_STRING,
        "source_ids": {"type": "array", "items": _NON_EMPTY_STRING},
        "re_hook": {"type": ["string", "null"]},
        "payoff": {"type": ["string", "null"]},
        "schema_version": {"type": "integer", "const": 1},
    },
}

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
        "story_plan",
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
        "story_plan": STORY_PLAN_SCHEMA,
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
                    "beats",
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
                    "beats": {
                        "type": "array",
                        "minItems": 1,
                        "items": STORY_BEAT_SCHEMA,
                    },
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
