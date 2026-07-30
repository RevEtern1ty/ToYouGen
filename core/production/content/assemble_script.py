from __future__ import annotations

from pathlib import Path

from core.application.artifacts.generated_revision_service import GeneratedArtifactRecorder
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.generate_outline import _validate_topic
from core.production.content.text_generation import (
    SceneScriptsDocument,
    load_selected_outline,
    load_selected_scene_scripts,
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

    scene_scripts_json = load_selected_scene_scripts(topic)
    scene_scripts = SceneScriptsDocument.from_dict(scene_scripts_json)
    validate_scene_scripts(scene_scripts)

    title = _load_outline_title(topic, artifacts)
    script_text = _assemble_script(title=title, scene_scripts=scene_scripts)
    validate_assembled_script(script_text)

    topic_dir = OUTPUT_DIR / topic
    topic_dir.mkdir(parents=True, exist_ok=True)
    script_path = write_text(topic_dir / "script.txt", script_text)
    GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        script_text,
        legacy_path="script.txt",
    )

    log(f"[TEXT] Script assembled | Path={script_path}")
    return {"script_path": str(script_path)}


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


def _load_outline_title(topic: str, artifacts: dict) -> str:
    outline = load_selected_outline(topic)
    title = str(outline.get("title") or "").strip()
    if not title:
        raise ValidationError("selected outline title is empty")
    return title
