from __future__ import annotations

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.generate_outline import (
    _context_config,
    _read_facts_text,
    _read_topic_context,
    _validate_topic,
)
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    load_selected_outline,
    load_selected_scene_plan,
    write_json,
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

    outline_json = load_selected_outline(topic)
    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
    )
    service.generate_scene_plan(
        topic=topic,
        outline_json=outline_json,
        context_text=_read_topic_context(topic),
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    scenes = load_selected_scene_plan(topic)
    scenes_path = write_json(topic_dir / "scenes.json", scenes)
    GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.SCENES),
        scenes,
        legacy_path="scenes.json",
    )
    log(f"[TEXT] Scenes generated | Path={scenes_path}")

    return {"scenes_path": str(scenes_path)}
