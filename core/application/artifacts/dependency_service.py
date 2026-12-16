"""Trace upstream changes to the artifacts that need review or regeneration."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.artifacts.stale import StaleReason, StaleState
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR


@dataclass(frozen=True)
class DependencyImpact:
    artifact_ref: ArtifactRef
    current: StaleState
    reason_if_activated: StaleReason
    source_revision_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "current": self.current.to_dict(),
            "reason_if_activated": self.reason_if_activated.value,
            "source_revision_id": self.source_revision_id,
        }


class LogicalDependencyTarget(str, Enum):
    VALIDATION = "validation"
    FACT_CHECK = "fact_check"
    TTS = "tts"
    IMAGES = "images"
    VIDEO_METADATA = "video_metadata"


class ArtifactDependencyService:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.approval_store = ApprovalStore(self.output_dir)
        self.draft_store = DraftStore(self.output_dir)

    def downstream_refs(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRef]:
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            return []
        if artifact_ref.kind == ArtifactKind.OUTLINE:
            return [
                ArtifactRef(ArtifactKind.SCENE_PLAN),
                *self._item_refs(topic_id, ArtifactKind.SCENE),
                *self._item_refs(topic_id, ArtifactKind.SCENE_SCRIPT),
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE_PLAN:
            return [
                *self._item_refs(topic_id, ArtifactKind.SCENE_SCRIPT),
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE:
            return [
                ArtifactRef(
                    ArtifactKind.SCENE_SCRIPT,
                    artifact_ref.item_id,
                ),
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
            return [ArtifactRef(ArtifactKind.FINAL_SCRIPT)]
        return []

    def downstream_logical_targets(
        self,
        artifact_ref: ArtifactRef,
    ) -> tuple[LogicalDependencyTarget, ...]:
        if artifact_ref.kind != ArtifactKind.FINAL_SCRIPT:
            return ()
        return (
            LogicalDependencyTarget.VALIDATION,
            LogicalDependencyTarget.FACT_CHECK,
            LogicalDependencyTarget.TTS,
            LogicalDependencyTarget.IMAGES,
            LogicalDependencyTarget.VIDEO_METADATA,
        )

    def calculate_impacts(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        source_revision_id: str,
        *,
        reason: StaleReason = StaleReason.UPSTREAM_REVISION_CHANGED,
    ) -> list[DependencyImpact]:
        return [
            DependencyImpact(
                artifact_ref=downstream,
                current=self.current_stale_state(topic_id, downstream),
                reason_if_activated=reason,
                source_revision_id=source_revision_id,
            )
            for downstream in self.downstream_refs(
                topic_id,
                artifact_ref,
            )
        ]

    def current_stale_state(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> StaleState:
        approval_path = self.approval_store.approval_path(
            topic_id,
            artifact_ref,
        )
        if approval_path.exists():
            approval = self.approval_store.load_approval(
                topic_id,
                artifact_ref,
            )
            if approval.metadata.get("is_stale"):
                return _state_from_metadata(approval.metadata)
        draft_path = self.draft_store.current_draft_path(
            topic_id,
            artifact_ref,
        )
        if draft_path.exists():
            draft = self.draft_store.load_current_draft(
                topic_id,
                artifact_ref,
            )
            if draft.is_stale:
                return _state_from_metadata(draft.metadata)
        return StaleState(stale=False)

    def _item_refs(
        self,
        topic_id: str,
        artifact_kind: ArtifactKind,
    ) -> list[ArtifactRef]:
        root = artifact_paths.artifact_collection_root(
            self.output_dir,
            topic_id,
            artifact_kind,
        )
        if not root.exists() or not root.is_dir():
            return []
        refs: list[ArtifactRef] = []
        for child in sorted(root.iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                refs.append(
                    ArtifactRef(artifact_kind, item_id=child.name)
                )
        return refs


def _state_from_metadata(metadata: dict[str, Any]) -> StaleState:
    reason_value = metadata.get("stale_reason_code")
    reason = None
    if isinstance(reason_value, str):
        try:
            reason = StaleReason(reason_value)
        except ValueError:
            pass
    upstream = metadata.get("stale_upstream")
    source_artifact = None
    if isinstance(upstream, dict):
        try:
            source_artifact = ArtifactRef.from_dict(upstream)
        except (TypeError, ValueError):
            pass
    source_revision_id = metadata.get("stale_upstream_revision_id")
    return StaleState(
        stale=True,
        reason=reason,
        source_artifact=source_artifact,
        source_revision_id=(
            source_revision_id
            if isinstance(source_revision_id, str)
            else None
        ),
    )
