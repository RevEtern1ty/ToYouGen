from __future__ import annotations

from core.production.content.text_generation.models import (
    OutlineDocument,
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


def validate_outline(outline: OutlineDocument) -> None:
    if not outline.sections:
        raise ValidationError("outline must have at least 1 section")

    _ensure_unique(
        [section.id for section in outline.sections],
        "outline section ids must be unique",
    )


def validate_scenes(scenes: ScenesDocument) -> None:
    if not scenes.scenes:
        raise ValidationError("scenes must have at least 1 scene")

    _ensure_unique(
        [scene.id for scene in scenes.scenes],
        "scene ids must be unique",
    )

    for scene in scenes.scenes:
        if not scene.narration_goal.strip():
            raise ValidationError(
                f"scene narration_goal cannot be empty: {scene.id}"
            )
        if scene.duration_sec_estimate <= 0:
            raise ValidationError(
                f"scene duration estimate must be > 0: {scene.id}"
            )
        if scene.image_count <= 0:
            raise ValidationError(f"scene image_count must be > 0: {scene.id}")


def validate_scene_scripts(scene_scripts: SceneScriptsDocument) -> None:
    if not scene_scripts.scenes:
        raise ValidationError("scene scripts must have at least 1 scene")

    _ensure_unique(
        [scene.id for scene in scene_scripts.scenes],
        "scene script ids must be unique",
    )

    for scene in scene_scripts.scenes:
        if not scene.narration.strip():
            raise ValidationError(
                f"scene script narration cannot be empty: {scene.id}"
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
