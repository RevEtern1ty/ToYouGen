from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone

from core.application.provenance import ProvenanceService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.approval import ApprovalPointer, ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore


class ApprovalService:
    def __init__(
        self,
        approval_store: ApprovalStore | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.approval_store = approval_store or ApprovalStore()
        self.revision_store = revision_store or RevisionStore()
        self.draft_store = draft_store or DraftStore()
        self.provenance_service = ProvenanceService(
            ProvenanceStore(self.approval_store.output_dir)
        )
        self.clock = clock or _utc_now

    def approve_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        approved_by: str = "user",
        comment: str | None = None,
    ) -> ApprovalPointer:
        self.revision_store.load_revision(topic, artifact_ref, revision_id)
        approval = ApprovalPointer(
            artifact_ref=artifact_ref,
            approved_target_kind=ApprovalTargetKind.REVISION,
            approved_target_id=revision_id,
            approved_at=_format_timestamp(self.clock()),
            approved_by=approved_by,
            comment=comment,
        )
        self.approval_store.save_approval(topic, approval)
        self._mark_downstream_stale(topic, artifact_ref, revision_id)
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_approved",
            actor=approved_by,
            to_id=revision_id,
            metadata={"target_kind": ApprovalTargetKind.REVISION.value},
        )
        return approval

    def approve_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        approved_by: str = "user",
        comment: str | None = None,
    ) -> ApprovalPointer:
        draft = self.draft_store.load_current_draft(topic, artifact_ref)
        revision = ArtifactRevisionService(self.revision_store).create_revision(
            topic,
            artifact_ref,
            draft.content,
            source=RevisionSource.MANUAL_EDIT,
            parent_revision_id=draft.base_revision_id,
            status="approved",
            metadata={
                "approved_from_draft": draft.draft_id,
                "draft_base_sha256": draft.base_sha256,
            },
        )
        approval = ApprovalPointer(
            artifact_ref=artifact_ref,
            approved_target_kind=ApprovalTargetKind.REVISION,
            approved_target_id=revision.revision_id,
            approved_at=_format_timestamp(self.clock()),
            approved_by=approved_by,
            comment=comment,
        )
        self.approval_store.save_approval(topic, approval)
        self._mark_downstream_stale(topic, artifact_ref, revision.revision_id)
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_approved",
            actor=approved_by,
            from_id=draft.draft_id,
            to_id=revision.revision_id,
            metadata={"target_kind": ApprovalTargetKind.REVISION.value},
        )
        return approval

    def load_approval(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ApprovalPointer:
        return self.approval_store.load_approval(topic, artifact_ref)

    def _mark_downstream_stale(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        target_id: str,
    ) -> None:
        for downstream_ref in self._downstream_refs(topic, artifact_ref):
            path = self.approval_store.approval_path(topic, downstream_ref)
            if not path.exists():
                continue
            approval = self.approval_store.load_approval(topic, downstream_ref)
            metadata = dict(approval.metadata)
            metadata.update(
                {
                    "is_stale": True,
                    "stale_reason": "upstream_changed",
                    "stale_upstream": artifact_ref.to_dict(),
                    "stale_upstream_target_id": target_id,
                }
            )
            self.approval_store.save_approval(
                topic,
                replace(approval, metadata=metadata),
            )

    def _downstream_refs(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRef]:
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            return []

        scene_scripts = self._scene_script_refs(topic)
        if artifact_ref.kind == ArtifactKind.OUTLINE:
            return [
                ArtifactRef(ArtifactKind.SCENES),
                *scene_scripts,
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENES:
            return [
                *scene_scripts,
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
            return [ArtifactRef(ArtifactKind.FINAL_SCRIPT)]
        return []

    def _scene_script_refs(self, topic: str) -> list[ArtifactRef]:
        root = artifact_paths.artifact_root(
            self.approval_store.output_dir,
            topic,
            ArtifactRef(ArtifactKind.SCENE_SCRIPT),
        )
        if not root.exists() or not root.is_dir():
            return []
        return [
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id=child.name)
            for child in sorted(root.iterdir())
            if child.is_dir() and not child.name.startswith(".")
        ]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )
