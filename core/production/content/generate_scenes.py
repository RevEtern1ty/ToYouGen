"""Expand the outline into an ordered scene plan."""

from __future__ import annotations

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.artifacts.generated_revision_service import (
    GeneratedArtifactRecorder,
)
from core.application.topic.validation import resolve_topic_path
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
import core.production.content.generate_outline as outline_generation
from core.production.content.generate_outline import (
    _context_config,
    _read_facts_text,
    _read_topic_context,
    _generation_revision_context,
    _validate_topic,
)
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    load_selected_scene_plan,
)
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    log(f"[TEXT] Generating scenes | Topic={topic} | Mock={mock}")

    _validate_topic(topic)
    artifacts = artifacts or {}
    context = context or {}

    outline_path = artifacts.get("outline_path")
    if not outline_path:
        raise ValidationError("outline_path artifact missing")

    compatibility = ArtifactCompatibilityService(OUTPUT_DIR)
    outline_json = compatibility.resolve_content(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
    )
    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
        data_dir=outline_generation.DATA_DIR,
        output_dir=OUTPUT_DIR,
        generation_run_id=context.get("generation_run_id"),
    )
    service.generate_scene_plan(
        topic=topic,
        outline_json=outline_json,
        context_text=_read_topic_context(topic),
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    scenes = load_selected_scene_plan(topic)
    recorder = GeneratedArtifactRecorder(OUTPUT_DIR)
    revision_context = _generation_revision_context(context, service, mock)
    revision = recorder.record_generated(
        topic,
        ArtifactRef(ArtifactKind.SCENE_PLAN),
        scenes,
        legacy_path="text_generation/scenes_selected.json",
        **revision_context,
    )
    for scene in scenes.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("id") or "").strip()
        if scene_id:
            recorder.record_generated(
                topic,
                ArtifactRef(ArtifactKind.SCENE, scene_id),
                scene,
                legacy_path=f"text_generation/scenes_selected.json:{scene_id}",
                **revision_context,
            )
    scenes_path = compatibility.materialize_active(
        topic,
        ArtifactRef(ArtifactKind.SCENE_PLAN),
    )
    if scenes_path is None:
        raise ValidationError("scene plan compatibility mirror was not materialized")
    log(f"[TEXT] Scenes generated | Path={scenes_path}")

    return {
        "scenes_path": str(scenes_path),
        "scenes_revision_id": revision.revision_id,
    }
