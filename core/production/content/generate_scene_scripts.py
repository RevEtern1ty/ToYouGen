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
    _generation_revision_context,
    _read_facts_text,
    _validate_topic,
)
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    load_selected_outline,
    load_selected_scene_plan,
    load_selected_scene_scripts,
    write_json,
)
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    log(f"[TEXT] Generating scene scripts | Topic={topic} | Mock={mock}")

    _validate_topic(topic)
    artifacts = artifacts or {}
    context = context or {}

    outline_path = artifacts.get("outline_path")
    scenes_path = artifacts.get("scenes_path")
    if not outline_path:
        raise ValidationError("outline_path artifact missing")
    if not scenes_path:
        raise ValidationError("scenes_path artifact missing")

    compatibility = ArtifactCompatibilityService(OUTPUT_DIR)
    outline_json = compatibility.resolve_content(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
    )
    scenes_json = compatibility.resolve_content(
        topic,
        ArtifactRef(ArtifactKind.SCENE_PLAN),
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
    service.generate_scene_scripts(
        topic=topic,
        outline_json=outline_json,
        scenes_json=scenes_json,
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    scene_scripts = load_selected_scene_scripts(topic)
    recorder = GeneratedArtifactRecorder(OUTPUT_DIR)
    revision_context = _generation_revision_context(context, service, mock)
    revision_ids: list[str] = []
    for scene in scene_scripts.get("scenes", []):
        if not isinstance(scene, dict):
            continue
        scene_id = str(scene.get("id") or "").strip()
        if scene_id:
            revision = recorder.record_generated(
                topic,
                ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
                scene,
                legacy_path=(
                    f"text_generation/scene_scripts_selected.json:{scene_id}"
                ),
                **revision_context,
            )
            revision_ids.append(revision.revision_id)
    scene_scripts_path = compatibility.materialize_scene_scripts(
        topic,
        scene_scripts,
    )
    log(f"[TEXT] Scene scripts generated | Path={scene_scripts_path}")

    return {
        "scene_scripts_path": str(scene_scripts_path),
        "scene_script_revision_ids": revision_ids,
    }
