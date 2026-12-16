"""Construct contained paths for versioned artifact data."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.paths import ensure_within_root


TEXT_FACTORY_DIR_NAME = "text_factory"
ARTIFACTS_DIR_NAME = "artifacts"

_SAFE_STORAGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_ARTIFACT_DIR_NAMES = {
    ArtifactKind.OUTLINE: "outline",
    ArtifactKind.SCENE_PLAN: "scene_plan",
    ArtifactKind.SCENE: "scenes",
    ArtifactKind.SCENE_SCRIPT: "scene_scripts",
    ArtifactKind.FINAL_SCRIPT: "final_script",
}


def artifact_root(output_dir: Path, topic: str, artifact_ref: ArtifactRef) -> Path:
    root = _artifact_root_unchecked(output_dir, topic, artifact_ref)
    return _contained_artifact_path(root, Path(output_dir))


def artifact_child_path(
    output_dir: Path,
    topic: str,
    artifact_ref: ArtifactRef,
    *parts: str,
) -> Path:
    root = _artifact_root_unchecked(output_dir, topic, artifact_ref)
    for part in parts:
        if (
            not isinstance(part, str)
            or not part
            or Path(part).is_absolute()
            or len(Path(part).parts) != 1
            or part in {".", ".."}
        ):
            raise ValueError("artifact child path components must be safe names")
        root /= part
    return _contained_artifact_path(root, Path(output_dir))


def _artifact_root_unchecked(
    output_dir: Path,
    topic: str,
    artifact_ref: ArtifactRef,
) -> Path:
    topic_id = validate_topic_id(topic)
    ref = _coerce_artifact_ref(artifact_ref)
    root = (
        Path(output_dir)
        / topic_id
        / TEXT_FACTORY_DIR_NAME
        / ARTIFACTS_DIR_NAME
        / _ARTIFACT_DIR_NAMES[ref.kind]
    )
    if ref.item_id is not None:
        validate_storage_id(ref.item_id, "artifact item_id")
        root = root / ref.item_id
    return root


def artifact_collection_root(
    output_dir: Path,
    topic: str,
    artifact_kind: ArtifactKind,
) -> Path:
    topic_id = validate_topic_id(topic)
    kind = ArtifactKind(artifact_kind)
    return _contained_artifact_path(
        Path(output_dir)
        / topic_id
        / TEXT_FACTORY_DIR_NAME
        / ARTIFACTS_DIR_NAME
        / _ARTIFACT_DIR_NAMES[kind],
        Path(output_dir),
    )


@lru_cache(maxsize=8192)
def _contained_artifact_path(path: Path, output_dir: Path) -> Path:
    """Reuse containment checks for immutable, storage-safe artifact paths."""

    return ensure_within_root(path, output_dir)


def validate_storage_id(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} must be a non-empty string")
    if Path(value).is_absolute() or len(Path(value).parts) != 1:
        raise ValueError(f"{field_name} must be a filename-safe value")
    if not _SAFE_STORAGE_ID_RE.fullmatch(value):
        raise ValueError(
            f"{field_name} must contain only letters, numbers, dot, underscore, and hyphen"
        )
    return value


def _coerce_artifact_ref(value: ArtifactRef | dict) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
