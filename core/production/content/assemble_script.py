from __future__ import annotations

from pathlib import Path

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
from core.production.content.generate_outline import (
    _generation_revision_context,
    _validate_topic,
)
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

    compatibility = ArtifactCompatibilityService(OUTPUT_DIR)
    scene_scripts_json = compatibility.active_scene_scripts_document(topic)
    scene_scripts = SceneScriptsDocument.from_dict(scene_scripts_json)
    validate_scene_scripts(scene_scripts)

    title = _load_outline_title(topic, compatibility)
    script_text = _assemble_script(title=title, scene_scripts=scene_scripts)
    validate_assembled_script(script_text)

    topic_dir = resolve_topic_path(OUTPUT_DIR, topic)
    topic_dir.mkdir(parents=True, exist_ok=True)
    revision = GeneratedArtifactRecorder(OUTPUT_DIR).record_generated(
        topic,
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        script_text,
        legacy_path="script.txt",
        **_generation_revision_context(
            context or {},
            _AssemblyProviderMetadata(mock),
            mock,
        ),
    )
    script_path = compatibility.materialize_active(
        topic,
        ArtifactRef(ArtifactKind.FINAL_SCRIPT),
    )
    if script_path is None:
        raise ValidationError("final script compatibility mirror was not materialized")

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
    compatibility: ArtifactCompatibilityService,
) -> str:
    outline = compatibility.resolve_content(
        topic,
        ArtifactRef(ArtifactKind.OUTLINE),
    )
    title = str(outline.get("title") or "").strip()
    if not title:
        raise ValidationError("selected outline title is empty")
    return title


class _AssemblyProviderMetadata:
    def __init__(self, mock: bool) -> None:
        self.provider = _NamedProvider("mock" if mock else "assembly")


class _NamedProvider:
    def __init__(self, name: str) -> None:
        self.name = name
