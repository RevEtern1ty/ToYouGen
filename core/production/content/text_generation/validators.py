"""Check generated documents against stage-specific content constraints."""

from __future__ import annotations

from core.production.content.text_generation.models import (
    OutlineDocument,
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
    ScenesDocument,
)
from exceptions.validation import ValidationError

AI_LANGUAGE_MODEL_PHRASE = "As an AI language model"
DISALLOWED_SCRIPT_MARKERS = (
    AI_LANGUAGE_MODEL_PHRASE,
    "TODO",
    "FIXME",
    "[INSERT",
    "[TODO",
)


def validate_outline(
    outline: OutlineDocument,
    *,
    expected_topic: str | None = None,
    require_story_plan: bool = False,
) -> None:
    _require_text(outline.topic, "outline topic")
    _require_text(outline.title, "outline title")
    _require_text(outline.language, "outline language")
    _require_text(outline.style, "outline style")
    if expected_topic is not None and outline.topic != expected_topic:
        raise ValidationError(
            f"outline topic '{outline.topic}' does not match '{expected_topic}'"
        )
    if outline.target_duration_sec <= 0:
        raise ValidationError("outline target_duration_sec must be > 0")
    if not outline.sections:
        raise ValidationError("outline must have at least 1 section")
    if require_story_plan and outline.story_plan is None:
        raise ValidationError("outline story_plan is required for new generation")

    _ensure_unique(
        [section.id for section in outline.sections],
        "outline section ids must be unique",
    )
    for section in outline.sections:
        _require_text(section.id, "outline section id")
        _require_text(section.title, f"outline section title: {section.id}")
        _require_text(section.purpose, f"outline section purpose: {section.id}")
        if not section.key_points:
            raise ValidationError(
                f"outline section key_points cannot be empty: {section.id}"
            )
        for key_point in section.key_points:
            _require_text(key_point, f"outline section key point: {section.id}")
        if section.estimated_duration_sec <= 0:
            raise ValidationError(
                f"outline section duration must be > 0: {section.id}"
            )


def validate_scenes(
    scenes: ScenesDocument,
    *,
    expected_topic: str | None = None,
    require_beats: bool = False,
) -> None:
    _require_text(scenes.topic, "scenes topic")
    if expected_topic is not None and scenes.topic != expected_topic:
        raise ValidationError(
            f"scenes topic '{scenes.topic}' does not match '{expected_topic}'"
        )
    if not scenes.scenes:
        raise ValidationError("scenes must have at least 1 scene")

    _ensure_unique(
        [scene.id for scene in scenes.scenes],
        "scene ids must be unique",
    )
    _ensure_unique(
        [str(scene.order) for scene in scenes.scenes],
        "scene order values must be unique",
    )

    actual_order = [scene.order for scene in scenes.scenes]
    expected_order = list(range(1, len(scenes.scenes) + 1))
    if actual_order != expected_order:
        raise ValidationError(
            f"scene order must be contiguous starting at 1: {actual_order}"
        )

    beat_ids: list[str] = []
    for scene in scenes.scenes:
        _validate_scene(scene, require_beats=require_beats)
        beat_ids.extend(beat.beat_id for beat in scene.beats)
    _ensure_unique(beat_ids, "story beat ids must be unique")


def validate_scenes_against_outline(
    scenes: ScenesDocument,
    outline: OutlineDocument,
    *,
    require_story_plan: bool = False,
    require_beats: bool = False,
) -> None:
    validate_outline(outline, require_story_plan=require_story_plan)
    validate_scenes(
        scenes,
        expected_topic=outline.topic,
        require_beats=require_beats,
    )
    section_order = {
        section.id: index
        for index, section in enumerate(outline.sections)
    }
    referenced_sections: list[str] = []

    for scene in scenes.scenes:
        if scene.section_id not in section_order:
            raise ValidationError(
                f"scene references unknown outline section: "
                f"{scene.id} -> {scene.section_id}"
            )
        referenced_sections.append(scene.section_id)

    missing_sections = [
        section.id
        for section in outline.sections
        if section.id not in referenced_sections
    ]
    if missing_sections:
        raise ValidationError(
            f"scene plan does not cover outline sections: {missing_sections}"
        )

    reference_order = [section_order[value] for value in referenced_sections]
    if reference_order != sorted(reference_order):
        raise ValidationError("scene plan does not follow outline section order")
    beat_count = sum(len(scene.beats) for scene in scenes.scenes)
    if require_beats and 480 <= outline.target_duration_sec <= 600:
        if not 12 <= beat_count <= 18:
            raise ValidationError(
                "an 8-10 minute story plan must contain 12-18 beats"
            )


def validate_scene_count_contract(
    scenes: ScenesDocument,
    *,
    scene_mode: str,
    fixed_scene_count: int | None,
    max_scenes: int,
) -> None:
    scene_count = len(scenes.scenes)
    if scene_count > max_scenes:
        raise ValidationError(
            f"scene plan has {scene_count} scenes; max_scenes is {max_scenes}"
        )
    if scene_mode == "fixed" and scene_count != fixed_scene_count:
        raise ValidationError(
            "scene plan count does not match fixed_scene_count: "
            f"expected {fixed_scene_count}, got {scene_count}"
        )


def _validate_scene(scene: ScenePlan, *, require_beats: bool = False) -> None:
    _require_text(scene.id, "scene id")
    _require_text(scene.section_id, f"scene section_id: {scene.id}")
    _require_text(scene.title, f"scene title: {scene.id}")
    _require_text(scene.narration_goal, f"scene narration_goal: {scene.id}")
    _require_text(scene.visual_summary, f"scene visual_summary: {scene.id}")
    _require_text(scene.mood, f"scene mood: {scene.id}")
    if scene.narration.strip():
        raise ValidationError(f"planned scene narration must be empty: {scene.id}")
    if scene.status != "planned":
        raise ValidationError(f"scene status must be 'planned': {scene.id}")
    if scene.order <= 0:
        raise ValidationError(f"scene order must be > 0: {scene.id}")
    if any(not value.strip() for value in scene.fact_claim_ids):
        raise ValidationError(f"scene fact_claim_ids cannot contain blanks: {scene.id}")
    _ensure_unique(
        scene.fact_claim_ids,
        f"scene fact_claim_ids must be unique: {scene.id}",
    )
    if scene.duration_sec_estimate <= 0:
        raise ValidationError(
            f"scene duration estimate must be > 0: {scene.id}"
        )
    if scene.image_count <= 0:
        raise ValidationError(f"scene image_count must be > 0: {scene.id}")
    if require_beats and not scene.beats:
        raise ValidationError(f"scene beats cannot be empty: {scene.id}")
    if scene.beats:
        planned_duration = sum(beat.expected_duration_sec for beat in scene.beats)
        if planned_duration != scene.duration_sec_estimate:
            raise ValidationError(
                "scene beat durations must match scene duration: "
                f"{scene.id} ({planned_duration} != "
                f"{scene.duration_sec_estimate})"
            )


def validate_scene_scripts(
    scene_scripts: SceneScriptsDocument,
    *,
    expected_topic: str | None = None,
) -> None:
    _require_text(scene_scripts.topic, "scene scripts topic")
    if expected_topic is not None and scene_scripts.topic != expected_topic:
        raise ValidationError(
            f"scene scripts topic '{scene_scripts.topic}' does not match "
            f"'{expected_topic}'"
        )
    if not scene_scripts.scenes:
        raise ValidationError("scene scripts must have at least 1 scene")

    _ensure_unique(
        [scene.id for scene in scene_scripts.scenes],
        "scene script ids must be unique",
    )

    for scene in scene_scripts.scenes:
        _validate_scene_script(scene)


def validate_scene_scripts_against_plan(
    scene_scripts: SceneScriptsDocument,
    scenes: ScenesDocument,
) -> None:
    validate_scenes(scenes)
    validate_scene_scripts(scene_scripts, expected_topic=scenes.topic)
    expected_ids = [scene.id for scene in scenes.scenes]
    actual_ids = [scene.id for scene in scene_scripts.scenes]
    if actual_ids != expected_ids:
        raise ValidationError(
            f"scene script ids must match scene plan order: "
            f"expected {expected_ids}, got {actual_ids}"
        )
    for scene_script, scene in zip(scene_scripts.scenes, scenes.scenes):
        validate_scene_script_against_plan(scene_script, scene)


def validate_scene_script_against_plan(
    scene_script: SceneScript,
    scene: ScenePlan,
) -> None:
    _validate_scene_script(scene_script)
    if scene_script.id != scene.id:
        raise ValidationError(
            f"scene script id '{scene_script.id}' does not match '{scene.id}'"
        )
    if scene_script.title != scene.title:
        raise ValidationError(
            f"scene script title does not match scene plan: {scene.id}"
        )
    if scene_script.estimated_duration_sec != scene.duration_sec_estimate:
        raise ValidationError(
            "scene script duration does not match scene plan: "
            f"{scene.id} ({scene_script.estimated_duration_sec} != "
            f"{scene.duration_sec_estimate})"
        )


def _validate_scene_script(scene: SceneScript) -> None:
    _require_text(scene.id, "scene script id")
    _require_text(scene.title, f"scene script title: {scene.id}")
    _require_text(scene.narration, f"scene script narration: {scene.id}")
    if scene.status != "written":
        raise ValidationError(f"scene script status must be 'written': {scene.id}")
    if scene.word_count <= 0:
        raise ValidationError(f"scene script word_count must be > 0: {scene.id}")
    actual_word_count = len(scene.narration.split())
    if scene.word_count != actual_word_count:
        raise ValidationError(
            f"scene script word_count mismatch: {scene.id} "
            f"({scene.word_count} != {actual_word_count})"
        )
    if scene.estimated_duration_sec <= 0:
        raise ValidationError(
            f"scene script duration must be > 0: {scene.id}"
        )


def validate_assembled_script(script_text: str) -> None:
    if not script_text or not script_text.strip():
        raise ValidationError("assembled script must not be empty")

    script_lower = script_text.lower()
    for marker in DISALLOWED_SCRIPT_MARKERS:
        if marker.lower() in script_lower:
            raise ValidationError(
                f"assembled script contains disallowed marker: {marker}"
            )


def _ensure_unique(values: list[str], message: str) -> None:
    seen = set()
    for value in values:
        if value in seen:
            raise ValidationError(message)
        seen.add(value)


def _require_text(value: str, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{label} cannot be empty")
