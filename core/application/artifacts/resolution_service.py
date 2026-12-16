"""Resolve the content and identity of the artifact selected for a workflow."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.errors import ArtifactNotAvailableError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ResolvedArtifact:
    artifact_ref: ArtifactRef
    target_kind: str
    target_id: str
    content: Any
    content_sha256: str
    approved: bool
    legacy_fallback: bool = False


class ArtifactResolutionService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        approval_store: ApprovalStore | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)

    def resolve(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        require_approval: bool = False,
        allow_legacy_fallback: bool = True,
        allow_stale_approval: bool = False,
    ) -> ResolvedArtifact:
        topic_id = validate_topic_id(topic)
        approval_path = self.approval_store.approval_path(topic_id, artifact_ref)
        if approval_path.exists():
            approval = self.approval_store.load_approval(topic_id, artifact_ref)
            if approval.metadata.get("is_stale") and not allow_stale_approval:
                raise ValidationError(
                    f"approved {artifact_ref.kind.value} is stale"
                )
            revision = self.revision_store.load_revision(
                topic_id,
                artifact_ref,
                approval.approved_revision_id,
            )
            if revision.content_sha256 != approval.approved_content_sha256:
                raise ValidationError(
                    "approved content hash does not match the referenced revision"
                )
            return _resolved(
                artifact_ref,
                "revision",
                revision.revision_id,
                revision.content,
                approved=True,
            )

        if require_approval:
            raise ValidationError(
                f"{artifact_ref.kind.value} must be approved before this operation"
            )

        revisions = self.revision_store.list_revisions(topic_id, artifact_ref)
        if revisions:
            revision = revisions[-1]
            return _resolved(
                artifact_ref,
                "revision",
                revision.revision_id,
                revision.content,
                approved=False,
            )

        if allow_legacy_fallback:
            legacy = self._load_legacy(topic_id, artifact_ref)
            if legacy is not None:
                content, path = legacy
                return _resolved(
                    artifact_ref,
                    "legacy",
                    path.name,
                    content,
                    approved=False,
                    legacy_fallback=True,
                )

        raise ArtifactNotAvailableError(
            f"no content is available for {artifact_ref.kind.value}"
        )

    def _load_legacy(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> tuple[Any, Path] | None:
        topic_root = ensure_within_root(self.output_dir / topic, self.output_dir)
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            path = _legacy_path(topic_root, "script.txt")
            if path.is_file():
                return path.read_text(encoding="utf-8"), path
            return None

        if artifact_ref.kind == ArtifactKind.OUTLINE:
            paths = (
                _legacy_path(
                    topic_root,
                    "text_generation",
                    "outline_selected.json",
                ),
                _legacy_path(topic_root, "outline.json"),
            )
            return _first_json(paths)
        if artifact_ref.kind in {ArtifactKind.SCENE_PLAN, ArtifactKind.SCENE}:
            paths = (
                _legacy_path(
                    topic_root,
                    "text_generation",
                    "scenes_selected.json",
                ),
                _legacy_path(topic_root, "scenes.json"),
            )
            loaded = _first_json(paths)
            if loaded is None or artifact_ref.kind == ArtifactKind.SCENE_PLAN:
                return loaded
            document, path = loaded
            return _find_scene(document, artifact_ref.artifact_id, path)
        if artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
            paths = (
                _legacy_path(
                    topic_root,
                    "text_generation",
                    "scene_scripts_selected.json",
                ),
                _legacy_path(topic_root, "scene_scripts.json"),
            )
            loaded = _first_json(paths)
            if loaded is None:
                return None
            document, path = loaded
            return _find_scene(document, artifact_ref.artifact_id, path)
        return None


def _resolved(
    artifact_ref: ArtifactRef,
    target_kind: str,
    target_id: str,
    content: Any,
    *,
    approved: bool,
    legacy_fallback: bool = False,
) -> ResolvedArtifact:
    return ResolvedArtifact(
        artifact_ref=artifact_ref,
        target_kind=target_kind,
        target_id=target_id,
        content=content,
        content_sha256=calculate_content_sha256(content),
        approved=approved,
        legacy_fallback=legacy_fallback,
    )


def _first_json(paths: tuple[Path, ...]) -> tuple[dict[str, Any], Path] | None:
    for path in paths:
        if path.exists():
            return read_json(path), path
    return None


def _legacy_path(topic_root: Path, *parts: str) -> Path:
    return ensure_within_root(topic_root.joinpath(*parts), topic_root)


def _find_scene(
    document: dict[str, Any],
    scene_id: str,
    path: Path,
) -> tuple[dict[str, Any], Path] | None:
    scenes = document.get("scenes")
    if not isinstance(scenes, list):
        raise ValidationError(f"legacy artifact must contain a scenes list: {path}")
    for scene in scenes:
        if isinstance(scene, dict) and scene.get("id") == scene_id:
            return scene, path
    return None
