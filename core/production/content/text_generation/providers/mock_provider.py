from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from core.production.content.text_generation.providers.base import (
    require_prompt,
    require_purpose,
)

ResponseFactory = Callable[[], str]


class MockTextProvider:
    """
    Deterministic no-network provider for structured text generation.
    """

    def __init__(
        self,
        response_factories: dict[str, ResponseFactory] | None = None,
    ) -> None:
        self._response_factories = dict(response_factories or {})
        self.model = "mock"
        self.last_request_metadata: dict[str, Any] = {}
        self.last_response_metadata: dict[str, Any] = {}
        self.last_usage_metadata: dict[str, Any] = {}
        self.last_cost_metadata: dict[str, Any] = {}

    def with_response_factory(
        self,
        purpose: str,
        response_factory: ResponseFactory,
    ) -> "MockTextProvider":
        factories = dict(self._response_factories)
        factories[require_purpose(purpose)] = response_factory
        return MockTextProvider(factories)

    def generate_text(
        self,
        prompt: str,
        *,
        purpose: str,
        config: object | None = None,
    ) -> str:
        require_prompt(prompt)
        purpose = require_purpose(purpose)
        self.last_request_metadata = {
            "purpose": purpose,
            "provider": "mock",
            "model": self.model,
            "prompt_chars": len(prompt),
            "prompt_bytes": len(prompt.encode("utf-8")),
        }

        response_factory = self._response_factories.get(purpose)
        if response_factory is not None:
            response = response_factory()
        else:
            response = _fallback_response(prompt, purpose)

        self.last_response_metadata = {
            "response_chars": len(response),
            "response_bytes": len(response.encode("utf-8")),
        }
        self.last_usage_metadata = {}
        self.last_cost_metadata = {}
        return response


def _fallback_response(prompt: str, purpose: str) -> str:
    if purpose == "outline":
        topic = _extract_field(prompt, "Topic") or "mock_topic"
        return _json(
            {
                "topic": _slug(topic),
                "title": topic.strip().title(),
                "language": "en",
                "target_duration_sec": 180,
                "style": "documentary",
                "sections": [
                    {
                        "id": "section_001",
                        "title": "Mock Section",
                        "purpose": "Provide deterministic mock outline coverage.",
                        "key_points": ["Mock provider uses no network."],
                        "estimated_duration_sec": 180,
                    }
                ],
            }
        )

    if purpose == "scene_plan":
        topic = _extract_field(prompt, "Topic") or "mock_topic"
        return _json(
            {
                "topic": _slug(topic),
                "scenes": [
                    {
                        "id": "scene_001",
                        "section_id": "section_001",
                        "order": 1,
                        "title": "Mock Scene",
                        "narration_goal": "Explain the deterministic mock scene.",
                        "narration": "",
                        "duration_sec_estimate": 45,
                        "visual_summary": "Simple documentary visual direction.",
                        "mood": "clear",
                        "image_count": 1,
                        "fact_claim_ids": [],
                        "status": "planned",
                    }
                ],
            }
        )

    if purpose == "scene_script":
        return _json(
            {
                "id": "scene_001",
                "title": "Mock Scene",
                "narration": "Mock Scene. This deterministic narration is produced without network access.",
                "word_count": 10,
                "estimated_duration_sec": 45,
                "status": "written",
            }
        )

    return _json({"text": "Mock provider response."})


def _extract_field(prompt: str, field_name: str) -> str:
    match = re.search(rf"^{re.escape(field_name)}:\s*(.+)$", prompt, re.MULTILINE)
    if not match:
        return ""
    return match.group(1).strip()


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_]+", "_", value.strip().lower().replace(" ", "_"))
    return slug.strip("_") or "mock_topic"


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)
