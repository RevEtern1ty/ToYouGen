from __future__ import annotations

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.application.artifacts.resolution_service import ArtifactResolutionService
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
    get_text_generation_dir,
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

    outline_json = ArtifactResolutionService(OUTPUT_DIR).resolve(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
        require_approval=True,
    ).content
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
    trace = getattr(service, "prompt_trace", lambda _key: {})("scene_plan")
    revision = GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.SCENES),
        scenes,
        legacy_path="text_generation/scenes_selected.json",
        prompt_revision_id=trace.get("prompt_revision_id"),
        generation_run_id=trace.get("generation_run_id"),
        provider=trace.get("provider"),
        model=trace.get("model"),
        metadata={
            "render_id": trace.get("render_id"),
            "prompt_source": trace.get("prompt_source"),
            "configuration_sha256": trace.get("configuration_sha256"),
        },
    )
    scenes_path = get_text_generation_dir(topic) / "scenes_selected.json"
    log(f"[TEXT] Scenes generated | Path={scenes_path}")

    return {
        "scenes_path": str(scenes_path),
        "scenes_revision_id": revision.revision_id,
    }
