"""Combine approved inputs and prompt templates into provider requests."""

from __future__ import annotations

import json
from typing import Any

from core.application.prompts.renderer import render_template
from core.domain.prompts import PromptStage, combine_prompt_sections
from core.infrastructure.storage.prompt_store import PromptTemplateStore


STYLE_PRESET_INSTRUCTIONS = {
    "science_documentary": (
        "Use precise, evidence-led documentary narration: concrete claims, "
        "clear causal transitions, restrained imagery, and an earned conclusion."
    ),
    "noir_narrative": (
        "Use atmospheric noir narration with controlled suspense, concise "
        "sensory detail, and no invented factual claims."
    ),
    "educational_explainer": (
        "Teach step by step with plain definitions, examples, signposting, "
        "and a concise recap."
    ),
    "custom": (
        "Follow the configured style and tone without adding an implicit "
        "brand, channel voice, or unsupported factual detail."
    ),
}


def build_outline_prompt(
    *,
    topic: str,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> str:
    return _render_default_prompt(
        PromptStage.OUTLINE,
        build_outline_prompt_variables(
            topic=topic,
            context_text=context_text,
            facts_text=facts_text,
            config=config,
        ),
    )


def build_outline_prompt_variables(
    *,
    topic: str,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> dict[str, str]:
    profile = _generation_profile(config)
    target_sections = get_config_value(config, "script.outline.target_sections", None)
    min_sections = get_config_value(config, "script.outline.min_sections", None)
    max_sections = get_config_value(config, "script.outline.max_sections", None)
    section_limits = _section_limits_text(target_sections, min_sections, max_sections)
    return {
        "topic": _clean_text(topic) or "unknown",
        "profile_block": _profile_block(profile),
        "context_text": _source_text(context_text, "No context provided."),
        "facts_text": _source_text(
            facts_text,
            "No local source statements provided.",
        ),
        "section_limits_suffix": (
            f"\n- {section_limits}" if section_limits else ""
        ),
        "output_schema": _json_block(
            {
                "topic": "string",
                "title": "string",
                "language": profile["language"],
                "target_duration_sec": profile["target_duration_sec"],
                "style": profile["style"],
                "story_plan": {
                    "audience": "string",
                    "core_promise": "string",
                    "opening_hook": "string",
                    "primary_question": "string",
                    "causal_spine": ["string", "string"],
                    "tension_or_uncertainty": "string",
                    "evidence_progression": ["string"],
                    "curiosity_gaps": ["string"],
                    "re_hook_points": ["string"],
                    "mini_payoffs": ["string"],
                    "final_payoff": "string",
                    "practical_conclusion": "string",
                    "callback": "string",
                    "optional_cta": None,
                    "strategy_preset": f"{profile['style']}_v1",
                    "strategy_version": "story_strategy_v1",
                    "schema_version": 1,
                },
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
    }


def build_scene_plan_prompt(
    *,
    topic: str,
    outline_json: dict,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> str:
    return _render_default_prompt(
        PromptStage.SCENE_PLAN,
        build_scene_plan_prompt_variables(
            topic=topic,
            outline_json=outline_json,
            context_text=context_text,
            facts_text=facts_text,
            config=config,
        ),
    )


def build_scene_plan_prompt_variables(
    *,
    topic: str,
    outline_json: dict,
    context_text: str,
    facts_text: str,
    config: object | None = None,
) -> dict[str, str]:
    profile = _generation_profile(config)
    scene_duration = get_config_value(config, "script.scenes.scene_duration_sec", None)
    min_duration = get_config_value(config, "script.scenes.min_scene_duration_sec", None)
    max_duration = get_config_value(config, "script.scenes.max_scene_duration_sec", None)
    images_per_scene = get_config_value(config, "script.scenes.images_per_scene", 2)
    scene_mode = get_config_value(config, "script.scene_mode", "auto")
    fixed_scene_count = get_config_value(config, "script.fixed_scene_count", None)
    max_scenes = get_config_value(config, "script.max_scenes", 50)
    if scene_mode == "fixed":
        scene_count_instruction = (
            f"- Return exactly {fixed_scene_count} scenes."
        )
    else:
        scene_count_instruction = (
            f"- Return no more than {max_scenes} scenes."
        )

    duration_text = _duration_limits_text(scene_duration, min_duration, max_duration)
    return {
        "topic": _clean_text(topic) or "unknown",
        "profile_block": _profile_block(profile),
        "outline_json": _json_block(outline_json),
        "context_text": _source_text(context_text, "No context provided."),
        "facts_text": _source_text(
            facts_text,
            "No local source statements provided.",
        ),
        "scene_count_instruction": scene_count_instruction,
        "duration_limits_suffix": (
            f"\n- {duration_text}" if duration_text else ""
        ),
        "images_per_scene": str(images_per_scene),
        "output_schema": _json_block(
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
                        "beats": [
                            {
                                "beat_id": "beat_001",
                                "function": "hook",
                                "summary": "string",
                                "script_range": "scene_001:0%-25%",
                                "visual_intent": "RESET_ATTENTION",
                                "expected_duration_sec": 15,
                                "evidence_requirement": "string",
                                "source_ids": [],
                                "re_hook": None,
                                "payoff": None,
                                "schema_version": 1,
                            }
                        ],
                    }
                ],
            }
        ),
    }


def build_scene_script_prompt(
    *,
    topic: str,
    scene: dict,
    outline_json: dict,
    facts_text: str,
    config: object | None = None,
) -> str:
    return _render_default_prompt(
        PromptStage.SCENE_SCRIPT,
        build_scene_script_prompt_variables(
            topic=topic,
            scene=scene,
            outline_json=outline_json,
            facts_text=facts_text,
            config=config,
        ),
    )


def build_scene_script_prompt_variables(
    *,
    topic: str,
    scene: dict,
    outline_json: dict,
    facts_text: str,
    config: object | None = None,
) -> dict[str, str]:
    profile = _generation_profile(config)
    words_per_minute = get_config_value(
        config,
        "script.quality.words_per_minute",
        get_config_value(config, "script.words_per_minute", 145),
    )
    return {
        "topic": _clean_text(topic) or "unknown",
        "profile_block": _profile_block(profile),
        "words_per_minute": str(words_per_minute),
        "outline_json": _json_block(outline_json),
        "scene_json": _json_block(scene),
        "facts_text": _source_text(
            facts_text,
            "No local source statements provided.",
        ),
        "output_schema": _json_block(
            {
                "id": scene.get("id", "scene_001"),
                "title": scene.get("title", "string"),
                "narration": "string",
                "word_count": 120,
                "estimated_duration_sec": scene.get(
                    "duration_sec_estimate",
                    45,
                ),
                "status": "written",
            }
        ),
    }


def _render_default_prompt(
    stage: PromptStage,
    variables: dict[str, str],
) -> str:
    revision = PromptTemplateStore().load_default_template(stage)
    system_text, user_text, _ = render_template(revision, variables)
    return combine_prompt_sections(system_text, user_text)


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
        "quality_enabled": get_config_value(
            config,
            "script.quality",
            None,
        )
        is not None,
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
        "target_audience": _first_config_value(
            config,
            ("script.quality.target_audience",),
            "general audience",
        ),
        "style_preset": _first_config_value(
            config,
            ("script.quality.style_preset",),
            "custom",
        ),
        "pacing": _first_config_value(
            config,
            ("script.quality.pacing",),
            "balanced",
        ),
        "require_cta": bool(
            get_config_value(config, "script.quality.require_cta", False)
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
    legacy_lines = [
        f"Language: {profile['language']}",
        f"Style: {profile['style']}",
        f"Tone: {profile['tone']}",
        f"Target duration seconds: {profile['target_duration_sec']}",
    ]
    if not profile["quality_enabled"]:
        return "\n".join(legacy_lines)
    configured_preset = str(profile["style_preset"])
    preset = (
        configured_preset
        if configured_preset in STYLE_PRESET_INSTRUCTIONS
        else "custom"
    )
    preset_instruction = STYLE_PRESET_INSTRUCTIONS[preset]
    return "\n".join(
        [
            *legacy_lines,
            f"Target audience: {profile['target_audience']}",
            f"Style preset: {preset}",
            f"Pacing: {profile['pacing']}",
            f"Style guidance: {preset_instruction}",
            (
                "Conclusion guidance: resolve the central question"
                + (
                    " and include a relevant call to action."
                    if profile["require_cta"]
                    else "."
                )
            ),
            (
                "Evidence policy: use only supplied local source statements "
                "as factual evidence. Never treat model output or an "
                "unsupported inference as evidence; retain valid "
                "[source:source_id] references when provided."
            ),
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
