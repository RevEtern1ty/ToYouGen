from __future__ import annotations

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.provenance import ProvenanceService
from core.domain.artifacts.approval import ApprovalPointer
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore


class ArtifactRestoreService:
    def __init__(
        self,
        revision_store: RevisionStore | None = None,
        approval_store: ApprovalStore | None = None,
        draft_store: DraftStore | None = None,
        revision_service: ArtifactRevisionService | None = None,
        approval_service: ApprovalService | None = None,
    ) -> None:
        self.revision_store = revision_store or RevisionStore()
        self.approval_store = approval_store or ApprovalStore()
        self.draft_store = draft_store or DraftStore()
        self.revision_service = revision_service or ArtifactRevisionService(
            self.revision_store
        )
        self.provenance_service = ProvenanceService(
            ProvenanceStore(self.approval_store.output_dir)
        )
        self.approval_service = approval_service or ApprovalService(
            self.approval_store,
            self.revision_store,
            self.draft_store,
        )

    def restore_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        approve: bool = True,
        approved_by: str = "user",
        comment: str | None = None,
    ) -> tuple[ArtifactRevision, ApprovalPointer | None]:
        source_revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            revision_id,
        )
        restored_revision = self.revision_service.create_revision(
            topic,
            artifact_ref,
            source_revision.content,
            source=RevisionSource.RESTORED,
            parent_revision_id=source_revision.revision_id,
            prompt_revision_id=source_revision.prompt_revision_id,
            generation_run_id=source_revision.generation_run_id,
            provider=source_revision.provider,
            model=source_revision.model,
            status="restored",
            metadata={"restored_from_revision_id": source_revision.revision_id},
        )
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_restored",
            actor=approved_by,
            from_id=revision_id,
            to_id=restored_revision.revision_id,
        )
        approval = None
        if approve:
            approval = self.approval_service.approve_revision(
                topic,
                artifact_ref,
                restored_revision.revision_id,
                approved_by=approved_by,
                comment=comment or f"Restored from {source_revision.revision_id}",
            )
        return restored_revision, approval
