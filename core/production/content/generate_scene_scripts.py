from __future__ import annotations

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.generate_outline import (
    _context_config,
    _read_facts_text,
    _validate_topic,
)
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    get_text_generation_dir,
    load_selected_scene_scripts,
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

    resolver = ArtifactResolutionService(OUTPUT_DIR)
    outline_json = resolver.resolve(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
        require_approval=True,
    ).content
    scenes_json = resolver.resolve(
        topic,
        ArtifactRef(ArtifactKind.SCENES),
        require_approval=True,
    ).content

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)

    service = StructuredTextGenerationService(
        mock=mock,
        config=_context_config(context),
    )
    service.generate_scene_scripts(
        topic=topic,
        outline_json=outline_json,
        scenes_json=scenes_json,
        facts_text=_read_facts_text(artifacts.get("facts_path")),
    )

    scene_scripts = load_selected_scene_scripts(topic)
    scene_scripts_path = get_text_generation_dir(topic) / "scene_scripts_selected.json"
    recorder = GeneratedArtifactRecorder(OUTPUT_DIR)
    for scene in scene_scripts.get("scenes", []):
        scene_id = str(scene.get("id") or "").strip()
        if scene_id:
            trace = getattr(service, "prompt_trace", lambda _key: {})(
                f"scene_script:{scene_id}"
            )
            recorder.record_generated(
                topic,
                ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id=scene_id),
                scene,
                legacy_path=f"text_generation/scene_scripts_selected.json:{scene_id}",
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
    log(f"[TEXT] Scene scripts generated | Path={scene_scripts_path}")

    return {"scene_scripts_path": str(scene_scripts_path)}
