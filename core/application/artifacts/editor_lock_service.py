from __future__ import annotations

from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage import lock_store
from exceptions.validation import ValidationError


class EditorLockConflict(ValidationError):
    pass


_TEXT_FACTORY_LOCKS = {
    ArtifactKind.OUTLINE: ("text_factory/artifacts/outline",),
    ArtifactKind.SCENES: ("text_factory/artifacts/scenes",),
    ArtifactKind.SCENE_SCRIPT: ("text_factory/artifacts/scene_scripts",),
    ArtifactKind.FINAL_SCRIPT: ("text_factory/artifacts/final_script",),
}
_LEGACY_LOCKS = {
    ArtifactKind.OUTLINE: ("outline.json", "text_generation/outline_selected.json"),
    ArtifactKind.SCENES: ("scenes.json", "text_generation/scenes_selected.json"),
    ArtifactKind.SCENE_SCRIPT: (
        "scene_scripts.json",
        "text_generation/scene_scripts_selected.json",
    ),
    ArtifactKind.FINAL_SCRIPT: ("script.txt",),
}


def ensure_editor_artifact_unlocked(topic: str, artifact_ref: ArtifactRef) -> None:
    ref = _coerce_artifact_ref(artifact_ref)
    if lock_store.is_topic_locked(topic):
        raise EditorLockConflict(f"Topic is locked: {topic}")

    for artifact_path in editor_artifact_lock_paths(ref):
        if lock_store.is_artifact_locked(topic, artifact_path):
            raise EditorLockConflict(f"Artifact is locked: {artifact_path}")


def editor_artifact_lock_paths(artifact_ref: ArtifactRef) -> tuple[str, ...]:
    ref = _coerce_artifact_ref(artifact_ref)
    paths = list(_TEXT_FACTORY_LOCKS[ref.kind])
    if ref.item_id:
        paths.append(f"{paths[0]}/{ref.item_id}")
    paths.extend(_LEGACY_LOCKS[ref.kind])
    return tuple(dict.fromkeys(paths))


def _coerce_artifact_ref(value: ArtifactRef | dict) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
