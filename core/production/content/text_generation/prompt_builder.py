from __future__ import annotations

import json
from typing import Any


def build_outline_prompt(
    *,
    topic: str,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> str:
    profile = _generation_profile(config)
    target_sections = get_config_value(config, "script.outline.target_sections", None)
    min_sections = get_config_value(config, "script.outline.min_sections", None)
    max_sections = get_config_value(config, "script.outline.max_sections", None)

    sections = [
        "You are planning a production-ready documentary script outline.",
        "",
        f"Topic: {_clean_text(topic) or 'unknown'}",
        _profile_block(profile),
        "",
        "Context:",
        _source_text(context_text, "No context provided."),
        "",
        "Local source statements and notes (not independently verified):",
        _source_text(facts_text, "No local source statements provided."),
        "",
        "Task:",
        "- Create a high-level outline for a scene-based narration video.",
        "- Use the provided local source statements as the factual boundary.",
        "- Do not invent unsupported facts, dates, sources, quotations, or statistics.",
        "- If a claim is uncertain, phrase it carefully instead of presenting it as certain.",
        "- Make each section useful for later scene planning and narration writing.",
    ]

    section_limits = _section_limits_text(target_sections, min_sections, max_sections)
    if section_limits:
        sections.extend(["- " + section_limits])

    sections.extend(
        [
            "",
            "Output requirements:",
            "- Return JSON only.",
            "- Do not include markdown fences, markdown tables, comments, or extra prose.",
            "- Do not include AI disclaimers.",
            "- Do not include placeholders such as TODO, FIXME, [INSERT], or [TODO].",
            "- Do not include fake sources.",
            "- Use stable ids like section_001, section_002.",
            "",
            "JSON schema:",
            _json_block(
                {
                    "topic": "string",
                    "title": "string",
                    "language": profile["language"],
                    "target_duration_sec": profile["target_duration_sec"],
                    "style": profile["style"],
                    "sections": [
                        {
                            "id": "section_001",
                            "title": "string",
                            "purpose": "string",
                            "key_points": ["string"],
                            "estimated_duration_sec": 240,
                        }
                    ],
                }
            ),
        ]
    )

    return "\n".join(sections)


def build_scene_plan_prompt(
    *,
    topic: str,
    outline_json: dict,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> str:
    profile = _generation_profile(config)
    scene_duration = get_config_value(config, "script.scenes.scene_duration_sec", None)
    min_duration = get_config_value(config, "script.scenes.min_scene_duration_sec", None)
    max_duration = get_config_value(config, "script.scenes.max_scene_duration_sec", None)
    images_per_scene = get_config_value(config, "script.scenes.images_per_scene", 2)
    scene_mode = get_config_value(config, "script.scene_mode", "auto")
    fixed_scene_count = get_config_value(config, "script.fixed_scene_count", None)
    max_scenes = get_config_value(config, "script.max_scenes", 50)

    sections = [
        "You are converting a documentary outline into a production scene plan.",
        "",
        f"Topic: {_clean_text(topic) or 'unknown'}",
        _profile_block(profile),
        "",
        "Outline JSON:",
        _json_block(outline_json),
        "",
        "Context:",
        _source_text(context_text, "No context provided."),
        "",
        "Local source statements and notes (not independently verified):",
        _source_text(facts_text, "No local source statements provided."),
        "",
        "Task:",
        "- Create a sequence of video scenes that covers the outline in order.",
        "- Each scene must have a clear narration goal and visual production direction.",
        "- Keep narration empty for this planning step.",
        "- Use the context, outline, and local source statements as the factual boundary.",
        "- Do not invent unsupported facts, dates, sources, quotations, or statistics.",
        "- If a claim is uncertain, phrase the narration goal carefully.",
        "- Include fact_claim_ids only when ids are present in the provided facts.",
    ]

    if scene_mode == "fixed":
        sections.append(f"- Return exactly {fixed_scene_count} scenes.")
    else:
        sections.append(f"- Return no more than {max_scenes} scenes.")

    duration_text = _duration_limits_text(scene_duration, min_duration, max_duration)
    if duration_text:
        sections.append("- " + duration_text)

    sections.extend(
        [
            f"- Use image_count={images_per_scene} unless a scene clearly needs another positive number.",
            "",
            "Output requirements:",
            "- Return JSON only.",
            "- Do not include markdown fences, markdown tables, comments, or extra prose.",
            "- Do not include AI disclaimers.",
            "- Do not include placeholders such as TODO, FIXME, [INSERT], or [TODO].",
            "- Do not include fake sources.",
            "- Use stable ids like scene_001, scene_002.",
            "- Set status to planned.",
            "",
            "JSON schema:",
            _json_block(
                {
                    "topic": "string",
                    "scenes": [
                        {
                            "id": "scene_001",
                            "section_id": "section_001",
                            "order": 1,
                            "title": "string",
                            "narration_goal": "string",
                            "narration": "",
                            "duration_sec_estimate": scene_duration or 45,
                            "visual_summary": "string",
                            "mood": "string",
                            "image_count": images_per_scene,
                            "fact_claim_ids": [],
                            "status": "planned",
                        }
                    ],
                }
            ),
        ]
    )

    return "\n".join(sections)


def build_scene_regeneration_prompt(
    *,
    topic: str,
    outline_json: dict,
    scenes_json: dict,
    scene: dict,
    facts_text: str,
    config: object | None = None,
) -> str:
    profile = _generation_profile(config)
    images_per_scene = get_config_value(config, "script.scenes.images_per_scene", 2)

    sections = [
        "You are revising one planned documentary video scene.",
        "",
        f"Topic: {_clean_text(topic) or 'unknown'}",
        _profile_block(profile),
        "",
        "Outline JSON:",
        _json_block(outline_json),
        "",
        "Current full scene plan JSON:",
        _json_block(scenes_json),
        "",
        "Target scene JSON:",
        _json_block(scene),
        "",
        "Local source statements and notes (not independently verified):",
        _source_text(facts_text, "No local source statements provided."),
        "",
        "Task:",
        "- Regenerate only the target scene plan.",
        "- Keep the scene id, section_id, and order exactly the same as the target scene.",
        "- Improve the title, narration_goal, visual_summary, mood, duration, and fact_claim_ids where useful.",
        "- Keep narration empty for this planning step.",
        "- Use the outline, current scene plan, and local source statements as the factual boundary.",
        "- Do not invent unsupported facts, dates, sources, quotations, or statistics.",
        "- If a claim is uncertain, phrase the narration goal carefully.",
        "- Include fact_claim_ids only when ids are present in the provided facts.",
        "",
        "Output requirements:",
        "- Return JSON only.",
        "- Return one scene object, not the full scene plan.",
        "- Do not include markdown fences, markdown tables, comments, or extra prose.",
        "- Do not include AI disclaimers.",
        "- Do not include placeholders such as TODO, FIXME, [INSERT], or [TODO].",
        "- Do not include fake sources.",
        "- Set status to planned.",
        "",
        "JSON schema:",
        _json_block(
            {
                "id": scene.get("id", "scene_001"),
                "section_id": scene.get("section_id", "section_001"),
                "order": scene.get("order", 1),
                "title": "string",
                "narration_goal": "string",
                "narration": "",
                "duration_sec_estimate": scene.get("duration_sec_estimate", 45),
                "visual_summary": "string",
                "mood": "string",
                "image_count": scene.get("image_count", images_per_scene),
                "fact_claim_ids": [],
                "status": "planned",
            }
        ),
    ]

    return "\n".join(sections)


def build_scene_script_prompt(
    *,
    topic: str,
    scene: dict,
    outline_json: dict,
    facts_text: str,
    config: object | None = None,
) -> str:
    profile = _generation_profile(config)
    words_per_minute = get_config_value(config, "script.words_per_minute", 145)

    sections = [
        "You are writing narration for one planned documentary video scene.",
        "",
        f"Topic: {_clean_text(topic) or 'unknown'}",
        _profile_block(profile),
        f"Words per minute target: {words_per_minute}",
        "",
        "Outline JSON:",
        _json_block(outline_json),
        "",
        "Scene JSON:",
        _json_block(scene),
        "",
        "Local source statements and notes (not independently verified):",
        _source_text(facts_text, "No local source statements provided."),
        "",
        "Task:",
        "- Write polished narration for this single scene only.",
        "- Make the narration suitable for voice-over in a scene-based video.",
        "- Match the scene narration_goal, mood, visual_summary, and duration estimate.",
        "- Use the outline and local source statements as the factual boundary.",
        "- Do not invent unsupported facts, dates, sources, quotations, or statistics.",
        "- If a claim is uncertain, phrase it carefully instead of presenting it as certain.",
        "- Do not mention production instructions, image prompts, or camera directions in the narration.",
        "",
        "Output requirements:",
        "- Return JSON only.",
        "- Do not include markdown fences, markdown tables, comments, or extra prose.",
        "- Do not include AI disclaimers.",
        "- Do not include placeholders such as TODO, FIXME, [INSERT], or [TODO].",
        "- Do not include fake sources.",
        "- Set status to written.",
        "",
        "JSON schema:",
        _json_block(
            {
                "id": scene.get("id", "scene_001"),
                "title": scene.get("title", "string"),
                "narration": "string",
                "word_count": 120,
                "estimated_duration_sec": scene.get("duration_sec_estimate", 45),
                "status": "written",
            }
        ),
    ]

    return "\n".join(sections)


def get_config_value(config: object | None, dotted_path: str, default: Any) -> Any:
    if config is None or not dotted_path:
        return default

    value: Any = config
    for key in dotted_path.split("."):
        if isinstance(value, dict):
            if key not in value:
                return default
            value = value[key]
            if value is None:
                return default
            continue

        if not hasattr(value, key):
            return default
        value = getattr(value, key)

        if value is None:
            return default

    return value


def _generation_profile(config: object | None) -> dict[str, Any]:
    return {
        "language": _first_config_value(
            config,
            ("script.language", "content.language", "language"),
            "en",
        ),
        "style": _first_config_value(
            config,
            ("script.style", "content.style", "target_style", "style"),
            "documentary",
        ),
        "tone": _first_config_value(
            config,
            ("script.tone", "content.tone", "target_tone", "tone"),
            "serious, narrative",
        ),
        "target_duration_sec": _first_config_value(
            config,
            (
                "script.target_duration_sec",
                "content.target_duration_sec",
                "target_duration_sec",
            ),
            1800,
        ),
    }


def _first_config_value(
    config: object | None,
    paths: tuple[str, ...],
    default: Any,
) -> Any:
    for path in paths:
        value = get_config_value(config, path, None)
        if value is not None and value != "":
            return value
    return default


def _profile_block(profile: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"Language: {profile['language']}",
            f"Style: {profile['style']}",
            f"Tone: {profile['tone']}",
            f"Target duration seconds: {profile['target_duration_sec']}",
        ]
    )


def _section_limits_text(
    target_sections: Any,
    min_sections: Any,
    max_sections: Any,
) -> str:
    parts = []
    if target_sections is not None:
        parts.append(f"target {target_sections} sections")
    if min_sections is not None:
        parts.append(f"minimum {min_sections}")
    if max_sections is not None:
        parts.append(f"maximum {max_sections}")
    if not parts:
        return ""
    return "Section count guidance: " + ", ".join(parts) + "."


def _duration_limits_text(
    scene_duration: Any,
    min_duration: Any,
    max_duration: Any,
) -> str:
    parts = []
    if scene_duration is not None:
        parts.append(f"target {scene_duration} seconds per scene")
    if min_duration is not None:
        parts.append(f"minimum {min_duration}")
    if max_duration is not None:
        parts.append(f"maximum {max_duration}")
    if not parts:
        return ""
    return "Scene duration guidance: " + ", ".join(parts) + "."


def _json_block(data: dict) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def _source_text(value: Any, fallback: str) -> str:
    text = _clean_text(value)
    return text or fallback


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()
