from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.provenance import ProvenanceService
from core.domain.artifacts.approval import ApprovalPointer, ApprovalSource
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
    ArtifactSource,
    ArtifactStatus,
)
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


class ApprovalService:
    def __init__(
        self,
        approval_store: ApprovalStore | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        *,
        revision_service: ArtifactRevisionService | None = None,
        draft_service: ArtifactDraftService | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.approval_store = approval_store or ApprovalStore()
        self.revision_store = revision_store or RevisionStore(
            self.approval_store.output_dir
        )
        self.draft_store = draft_store or DraftStore(self.approval_store.output_dir)
        self.revision_service = revision_service or ArtifactRevisionService(
            self.revision_store
        )
        self.draft_service = draft_service or ArtifactDraftService(
            self.draft_store,
            self.revision_store,
            approval_store=self.approval_store,
        )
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
        approval_source: ApprovalSource = ApprovalSource.USER,
    ) -> ApprovalPointer:
        revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            revision_id,
        )
        previous_revision_id = self._previous_revision_id(topic, artifact_ref)
        metadata = {"approved_by": approved_by}
        if comment is not None:
            metadata["comment"] = comment
        approval = ApprovalPointer(
            topic_id=topic,
            artifact_ref=artifact_ref,
            approved_revision_id=revision.revision_id,
            approved_content_sha256=revision.content_sha256,
            approved_at=_format_timestamp(self.clock()),
            approval_source=approval_source,
            metadata=metadata,
        )
        self.approval_store.save_approval(topic, approval)
        if previous_revision_id != revision.revision_id:
            self.mark_downstream_stale(
                topic,
                artifact_ref,
                revision.revision_id,
            )
            self._mark_current_draft_stale(topic, artifact_ref, revision)
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_approved",
            actor=approved_by,
            from_id=previous_revision_id,
            to_id=revision.revision_id,
            metadata={"approval_source": approval_source.value},
        )
        return approval

    def approve_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        expected_current_content_sha256: str | None = None,
        approved_by: str = "user",
        comment: str | None = None,
    ) -> ApprovalPointer:
        draft = self.draft_service.get_current_draft(topic, artifact_ref)
        if (
            expected_current_content_sha256 is not None
            and draft.current_content_sha256 != expected_current_content_sha256
        ):
            raise ArtifactConflictError("draft changed before approval")
        revision = self.revision_service.create_revision(
            topic,
            artifact_ref,
            draft.content,
            source=ArtifactSource.MANUAL_EDIT,
            parent_revision_id=draft.base_revision_id,
            status=ArtifactStatus.APPROVED,
            metadata={
                "draft_id": draft.draft_id,
                "draft_content_sha256": draft.current_content_sha256,
                "edited_by": draft.metadata.get("updated_by", approved_by),
            },
        )
        current = self.draft_service.get_current_draft(topic, artifact_ref)
        if (
            current.current_content_sha256 != draft.current_content_sha256
            or current.updated_at != draft.updated_at
        ):
            raise ArtifactConflictError("draft changed before approval")
        return self.approve_revision(
            topic,
            artifact_ref,
            revision.revision_id,
            approved_by=approved_by,
            comment=comment,
            approval_source=ApprovalSource.USER,
        )

    approve_current_draft = approve_draft

    def get_approved_artifact(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactRevision:
        approval = self.approval_store.load_approval(topic, artifact_ref)
        revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            approval.approved_revision_id,
        )
        if revision.content_sha256 != approval.approved_content_sha256:
            raise ValidationError(
                "approved content hash does not match the referenced revision"
            )
        return revision

    def load_approval(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ApprovalPointer:
        return self.approval_store.load_approval(topic, artifact_ref)

    def mark_downstream_stale(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> None:
        for downstream_ref in self._downstream_refs(topic, artifact_ref):
            path = self.approval_store.approval_path(topic, downstream_ref)
            if path.exists():
                approval = self.approval_store.load_approval(topic, downstream_ref)
                metadata = dict(approval.metadata)
                metadata.update(
                    {
                        "is_stale": True,
                        "stale_reason": "upstream_changed",
                        "stale_upstream": artifact_ref.to_dict(),
                        "stale_upstream_revision_id": revision_id,
                    }
                )
                self.approval_store.save_approval(
                    topic,
                    replace(approval, metadata=metadata),
                )
            self.draft_service.mark_stale(
                topic,
                downstream_ref,
                reason="upstream_changed",
                upstream=artifact_ref,
                upstream_revision_id=revision_id,
            )

    def _mark_current_draft_stale(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision: ArtifactRevision,
    ) -> None:
        path = self.draft_store.current_draft_path(topic, artifact_ref)
        if not path.exists():
            return
        draft = self.draft_store.load_current_draft(topic, artifact_ref)
        if (
            draft.base_revision_id == revision.revision_id
            or draft.current_content_sha256 == revision.content_sha256
        ):
            return
        self.draft_service.mark_stale(
            topic,
            artifact_ref,
            reason="approved_revision_changed",
            upstream=artifact_ref,
            upstream_revision_id=revision.revision_id,
        )

    def _previous_revision_id(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> str | None:
        path = self.approval_store.approval_path(topic, artifact_ref)
        if not path.exists():
            return None
        return self.approval_store.load_approval(
            topic,
            artifact_ref,
        ).approved_revision_id

    def _downstream_refs(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRef]:
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            return []

        scene_refs = self._item_refs(topic, ArtifactKind.SCENE)
        script_refs = self._item_refs(topic, ArtifactKind.SCENE_SCRIPT)
        if artifact_ref.kind == ArtifactKind.OUTLINE:
            return [
                ArtifactRef(ArtifactKind.SCENE_PLAN),
                *scene_refs,
                *script_refs,
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE_PLAN:
            return [
                *scene_refs,
                *script_refs,
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE:
            return [
                ArtifactRef(ArtifactKind.SCENE_SCRIPT, artifact_ref.item_id),
                ArtifactRef(ArtifactKind.FINAL_SCRIPT),
            ]
        if artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
            return [ArtifactRef(ArtifactKind.FINAL_SCRIPT)]
        return []

    def _item_refs(
        self,
        topic: str,
        artifact_kind: ArtifactKind,
    ) -> list[ArtifactRef]:
        root = artifact_paths.artifact_collection_root(
            self.approval_store.output_dir,
            topic,
            artifact_kind,
        )
        if not root.exists() or not root.is_dir():
            return []
        refs: list[ArtifactRef] = []
        for child in sorted(root.iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                artifact_paths.validate_storage_id(child.name, "artifact item_id")
                refs.append(ArtifactRef(artifact_kind, item_id=child.name))
        return refs


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
