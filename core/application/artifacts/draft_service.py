from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from core.application.provenance import ProvenanceService
from core.domain.artifacts.draft import DRAFT_CURRENT_ID, ArtifactDraft
from core.domain.artifacts.revision import ArtifactRef, calculate_content_sha256
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


class ArtifactDraftService:
    def __init__(
        self,
        draft_store: DraftStore | None = None,
        revision_store: RevisionStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.draft_store = draft_store or DraftStore()
        self.revision_store = revision_store or RevisionStore()
        self.provenance_service = ProvenanceService(
            ProvenanceStore(self.draft_store.output_dir)
        )
        self.clock = clock or _utc_now

    def save_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        base_revision_id: str,
        base_sha256: str,
        content: Any,
        editor_state: dict[str, Any] | None = None,
        updated_by: str = "manual_edit",
    ) -> ArtifactDraft:
        base_revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            base_revision_id,
        )
        if base_revision.content_sha256 != base_sha256:
            raise ValidationError("Draft base hash does not match revision")

        draft = ArtifactDraft(
            draft_id=DRAFT_CURRENT_ID,
            artifact_ref=artifact_ref,
            base_revision_id=base_revision_id,
            base_sha256=base_sha256,
            updated_at=_format_timestamp(self.clock()),
            updated_by=updated_by,
            is_stale=False,
            content=content,
            editor_state=editor_state or {},
        )
        self.draft_store.save_current_draft(topic, draft)
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_draft_saved",
            actor=updated_by,
            from_id=base_revision_id,
            to_id=DRAFT_CURRENT_ID,
            metadata={"content_sha256": calculate_content_sha256(content)},
        )
        return draft

    def load_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactDraft:
        return self.draft_store.load_current_draft(topic, artifact_ref)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )
