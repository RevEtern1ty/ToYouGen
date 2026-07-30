from __future__ import annotations

import json
import re
from typing import Any

from core.production.content.text_generation.prompt_builder import get_config_value


class MockStructuredTextGenerationEngine:
    """
    Deterministic structured text generator for tests and smoke runs.
    """

    def generate_outline(
        self,
        *,
        topic: str,
        context_text: str,
        facts_text: str,
        config: object | None = None,
    ) -> str:
        facts = _extract_source_lines(facts_text) or _extract_sentences(context_text)
        if not facts:
            facts = [f"{_title_from_topic(topic)} is introduced from the provided topic context."]

        section_count = _outline_section_count(config, len(facts))
        duration = int(get_config_value(config, "script.target_duration_sec", 1800))
        duration_per_section = max(30, duration // section_count)

        labels = ("Context", "Turning Point", "Legacy", "Details", "Conclusion")
        sections = []
        for index in range(section_count):
            fact = facts[index % len(facts)]
            section_number = index + 1
            sections.append(
                {
                    "id": f"section_{section_number:03d}",
                    "title": f"{labels[index % len(labels)]}: {_short_title(fact)}",
                    "purpose": f"Explain the role of this point in the story: {fact}",
                    "key_points": [fact],
                    "estimated_duration_sec": duration_per_section,
                }
            )

        payload = {
            "topic": topic,
            "title": _title_from_topic(topic),
            "language": get_config_value(config, "script.language", "en"),
            "target_duration_sec": duration,
            "style": get_config_value(config, "script.style", "documentary"),
            "sections": sections,
        }
        return _json(payload)

    def generate_scene_plan(
        self,
        *,
        topic: str,
        outline_json: dict,
        context_text: str,
        facts_text: str,
        config: object | None = None,
    ) -> str:
        sections = outline_json.get("sections") or []
        if not isinstance(sections, list) or not sections:
            sections = [
                {
                    "id": "section_001",
                    "title": _title_from_topic(topic),
                    "purpose": "Introduce the topic.",
                    "key_points": _extract_source_lines(facts_text)
                    or _extract_sentences(context_text)
                    or [_title_from_topic(topic)],
                    "estimated_duration_sec": 45,
                }
            ]

        image_count = int(
            get_config_value(
                config,
                "images.images_per_scene",
                get_config_value(config, "script.scenes.images_per_scene", 2),
            )
        )

        scene_count = len(sections)
        if get_config_value(config, "script.scene_mode", "auto") == "fixed":
            scene_count = int(
                get_config_value(config, "script.fixed_scene_count", scene_count)
            )

        scenes = []
        for index in range(1, scene_count + 1):
            section_index = min(
                ((index - 1) * len(sections)) // scene_count,
                len(sections) - 1,
            )
            section = sections[section_index]
            section_id = str(section.get("id") or f"section_{index:03d}")
            key_points = section.get("key_points") or []
            if not isinstance(key_points, list):
                key_points = []
            point = str(
                key_points[0]
                if key_points
                else section.get("purpose") or section.get("title") or topic
            )
            duration = int(section.get("estimated_duration_sec") or 45)

            scenes.append(
                {
                    "id": f"scene_{index:03d}",
                    "section_id": section_id,
                    "order": index,
                    "title": str(section.get("title") or f"Scene {index}"),
                    "narration_goal": f"Turn this verified point into clear narration: {point}",
                    "narration": "",
                    "duration_sec_estimate": max(15, duration),
                    "visual_summary": f"Documentary visuals supporting: {point}",
                    "mood": "clear, grounded, documentary",
                    "image_count": max(1, image_count),
                    "fact_claim_ids": [],
                    "status": "planned",
                }
            )

        return _json({"topic": topic, "scenes": scenes})

    def generate_scene(
        self,
        *,
        topic: str,
        outline_json: dict,
        scenes_json: dict,
        scene: dict,
        facts_text: str,
        config: object | None = None,
    ) -> str:
        source_lines = _extract_source_lines(facts_text)
        supporting_point = (
            source_lines[0]
            if source_lines
            else str(scene.get("narration_goal") or scene.get("title") or topic)
        )
        image_count = int(
            scene.get("image_count")
            or get_config_value(
                config,
                "images.images_per_scene",
                get_config_value(config, "script.scenes.images_per_scene", 2),
            )
        )
        duration = int(scene.get("duration_sec_estimate") or 45)
        title = str(scene.get("title") or scene.get("id") or "Scene")

        payload = {
            "id": str(scene.get("id") or "scene_001"),
            "section_id": str(scene.get("section_id") or "section_001"),
            "order": int(scene.get("order") or 1),
            "title": f"{title} - regenerated",
            "narration_goal": (
                "Refine this verified point into clear narration: "
                f"{supporting_point}"
            ),
            "narration": "",
            "duration_sec_estimate": max(15, duration),
            "visual_summary": f"Updated documentary visuals supporting: {supporting_point}",
            "mood": "focused, grounded, documentary",
            "image_count": max(1, image_count),
            "fact_claim_ids": [
                value
                for value in scene.get("fact_claim_ids", [])
                if isinstance(value, str) and value.strip()
            ],
            "status": "planned",
        }
        return _json(payload)

    def generate_scene_script(
        self,
        *,
        topic: str,
        scene: dict,
        outline_json: dict,
        facts_text: str,
        config: object | None = None,
    ) -> str:
        title = str(scene.get("title") or scene.get("id") or "Scene")
        goal = str(scene.get("narration_goal") or "")
        source_lines = _extract_source_lines(facts_text)
        supporting_fact = source_lines[0] if source_lines else goal
        narration = (
            f"{title}. {goal} "
            f"The core verified point is this: {supporting_fact}. "
            "Presented plainly, it gives the viewer a stable path from context to consequence."
        )
        narration = _normalize_space(narration)

        payload = {
            "id": str(scene.get("id") or "scene_001"),
            "title": title,
            "narration": narration,
            "word_count": len(narration.split()),
            "estimated_duration_sec": int(scene.get("duration_sec_estimate") or 45),
            "status": "written",
        }
        return _json(payload)


def _outline_section_count(config: object | None, fact_count: int) -> int:
    fixed = get_config_value(config, "script.fixed_scene_count", None)
    if fixed:
        return max(1, min(int(fixed), 5))

    target = get_config_value(config, "script.outline.target_sections", None)
    if target:
        return max(1, min(int(target), 5))

    return max(1, min(fact_count, 3))


def _extract_source_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = line.lstrip("-").strip()
        if ":" in line and re.match(r"^[A-Za-z0-9_-]+:", line):
            line = line.split(":", 1)[1].strip()
        if line:
            lines.append(line.rstrip(".") + ".")
    return lines


def _extract_sentences(text: str) -> list[str]:
    return [
        _normalize_space(part).rstrip(".") + "."
        for part in re.split(r"(?<=[.!?])\s+", str(text or "").strip())
        if _normalize_space(part)
    ]


def _title_from_topic(topic: str) -> str:
    return str(topic or "Untitled").replace("_", " ").strip().title()


def _short_title(text: str) -> str:
    words = _normalize_space(text).strip(".").split()
    if not words:
        return "Key Point"
    return " ".join(words[:6])


def _normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False)
