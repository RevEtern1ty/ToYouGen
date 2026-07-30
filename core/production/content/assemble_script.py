from __future__ import annotations

from pathlib import Path

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.generate_outline import _validate_topic
from core.production.content.text_generation import (
    SceneScriptsDocument,
    validate_assembled_script,
    validate_scene_scripts,
    write_text,
)
from exceptions.validation import ValidationError


def run(
    topic: str,
    artifacts: dict | None = None,
    mock: bool = False,
    context: dict | None = None,
) -> dict:
    log(f"[TEXT] Assembling script | Topic={topic} | Mock={mock}")

    _validate_topic(topic)
    artifacts = artifacts or {}

    scene_scripts_path = artifacts.get("scene_scripts_path")
    if not scene_scripts_path:
        raise ValidationError("scene_scripts_path artifact missing")

    resolver = ArtifactResolutionService(OUTPUT_DIR)
    scenes = resolver.resolve(
        topic,
        ArtifactRef(ArtifactKind.SCENES),
        require_approval=True,
    ).content
    scene_scripts_json = {
        "topic": topic,
        "scenes": [
            resolver.resolve(
                topic,
                ArtifactRef(
                    ArtifactKind.SCENE_SCRIPT,
                    item_id=str(scene.get("id") or "").strip(),
                ),
                require_approval=True,
            ).content
            for scene in scenes.get("scenes", [])
            if str(scene.get("id") or "").strip()
        ],
    }
    scene_scripts = SceneScriptsDocument.from_dict(scene_scripts_json)
    validate_scene_scripts(scene_scripts)

    title = _load_outline_title(topic, resolver)
    script_text = _assemble_script(title=title, scene_scripts=scene_scripts)
    validate_assembled_script(script_text)

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)
    script_path = write_text(
        topic_dir / "text_generation" / "final_script_generated.txt",
        script_text,
    )
    revision = GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        script_text,
        legacy_path="text_generation/final_script_generated.txt",
    )

    log(f"[TEXT] Script assembled | Path={script_path}")
    return {
        "script_path": str(script_path),
        "final_script_revision_id": revision.revision_id,
    }


def _assemble_script(
    *,
    title: str,
    scene_scripts: SceneScriptsDocument,
) -> str:
    lines: list[str] = []

    if title:
        lines.append(f"Title: {title}")
        lines.append("")

    for index, scene in enumerate(scene_scripts.scenes, start=1):
        scene_title = scene.title.strip() or f"Scene {index}"
        lines.append(f"Scene {index}: {scene_title}")
        lines.append(scene.narration.strip())
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _load_outline_title(
    topic: str,
    resolver: ArtifactResolutionService,
) -> str:
    outline = resolver.resolve(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
        require_approval=True,
    ).content
    title = str(outline.get("title") or "").strip()
    if not title:
        raise ValidationError("selected outline title is empty")
    return title
