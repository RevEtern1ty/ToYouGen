from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.revision_store import RevisionStore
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

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "target_kind": self.target_kind,
            "target_id": self.target_id,
            "content_sha256": self.content_sha256,
            "approved": self.approved,
            "legacy_fallback": self.legacy_fallback,
            "content": self.content,
        }


class ArtifactResolutionService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        approval_store: ApprovalStore | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.draft_store = draft_store or DraftStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)

    def resolve(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        allow_draft: bool = False,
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
                    f"Approved {artifact_ref.kind.value} is stale: "
                    f"{approval.metadata.get('stale_reason', 'upstream changed')}"
                )
            if approval.approved_target_kind == ApprovalTargetKind.DRAFT:
                draft = self.draft_store.load_current_draft(topic_id, artifact_ref)
                return self._resolved(
                    artifact_ref,
                    "draft",
                    draft.draft_id,
                    draft.content,
                    approved=True,
                )
            revision = self.revision_store.load_revision(
                topic_id,
                artifact_ref,
                approval.approved_target_id,
            )
            return self._resolved(
                artifact_ref,
                "revision",
                revision.revision_id,
                revision.content,
                approved=True,
            )

        draft_path = self.draft_store.current_draft_path(topic_id, artifact_ref)
        if allow_draft and draft_path.exists():
            draft = self.draft_store.load_current_draft(topic_id, artifact_ref)
            return self._resolved(
                artifact_ref,
                "draft",
                draft.draft_id,
                draft.content,
                approved=False,
            )

        if require_approval:
            raise ValidationError(
                f"{artifact_ref.kind.value} must be approved before this operation"
            )

        revisions = self.revision_store.list_revisions(topic_id, artifact_ref)
        if revisions:
            revision = max(
                revisions,
                key=lambda item: (item.created_at, item.revision_id),
            )
            return self._resolved(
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
                return self._resolved(
                    artifact_ref,
                    "legacy",
                    path.name,
                    content,
                    approved=False,
                    legacy_fallback=True,
                )

        raise ValidationError(
            f"No content is available for {artifact_ref.kind.value}"
        )

    @staticmethod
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

    def _load_legacy(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> tuple[Any, Path] | None:
        topic_root = ensure_within_root(self.output_dir / topic, self.output_dir)
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            path = topic_root / "script.txt"
            if path.is_file():
                return path.read_text(encoding="utf-8"), path
            return None

        filename = {
            ArtifactKind.OUTLINE: "outline.json",
            ArtifactKind.SCENES: "scenes.json",
            ArtifactKind.SCENE_SCRIPT: "scene_scripts.json",
        }[artifact_ref.kind]
        path = topic_root / filename
        if not path.is_file():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        if artifact_ref.kind != ArtifactKind.SCENE_SCRIPT:
            return payload, path
        for scene in payload.get("scenes", []):
            if isinstance(scene, dict) and scene.get("id") == artifact_ref.item_id:
                return scene, path
        return None
