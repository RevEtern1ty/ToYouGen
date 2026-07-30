from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any

from core.application.provenance import ProvenanceService
from core.domain.artifacts.draft import (
    DRAFT_CURRENT_ID,
    ArtifactDraft,
    DraftValidationState,
)
from core.domain.artifacts.errors import ArtifactConflictError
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
        self.revision_store = revision_store or RevisionStore(
            self.draft_store.output_dir
        )
        self.provenance_service = ProvenanceService(
            ProvenanceStore(self.draft_store.output_dir)
        )
        self.clock = clock or _utc_now

    def create_draft_from_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        content: Any | None = None,
        validation_state: DraftValidationState = DraftValidationState.UNCHECKED,
        metadata: dict[str, Any] | None = None,
        updated_by: str = "user",
    ) -> ArtifactDraft:
        revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            revision_id,
        )
        draft_content = revision.content if content is None else content
        draft = self._build_draft(
            topic,
            artifact_ref,
            base_revision_id=revision.revision_id,
            base_content_sha256=revision.content_sha256,
            content=draft_content,
            validation_state=validation_state,
            metadata=_with_actor(metadata, updated_by),
        )
        self.draft_store.compare_and_swap_current_draft(
            topic,
            draft,
            expected_content_sha256=None,
        )
        self._record_saved(topic, artifact_ref, draft, updated_by)
        return draft

    def save_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        content: Any,
        *,
        expected_current_content_sha256: str,
        validation_state: DraftValidationState = DraftValidationState.UNCHECKED,
        metadata: dict[str, Any] | None = None,
        updated_by: str = "user",
    ) -> ArtifactDraft:
        if not expected_current_content_sha256:
            raise ArtifactConflictError(
                "expected_current_content_sha256 is required"
            )
        current = self.get_current_draft(topic, artifact_ref)
        base_revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            current.base_revision_id,
        )
        if base_revision.content_sha256 != current.base_content_sha256:
            raise ValidationError("draft base revision hash no longer matches")

        draft = self._build_draft(
            topic,
            artifact_ref,
            base_revision_id=current.base_revision_id,
            base_content_sha256=current.base_content_sha256,
            content=content,
            validation_state=validation_state,
            metadata=_with_actor(metadata, updated_by),
        )
        self.draft_store.compare_and_swap_current_draft(
            topic,
            draft,
            expected_content_sha256=expected_current_content_sha256,
        )
        self._record_saved(topic, artifact_ref, draft, updated_by)
        return draft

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
        expected_current_content_sha256: str | None = None,
    ) -> ArtifactDraft:
        base_revision = self.revision_store.load_revision(
            topic,
            artifact_ref,
            base_revision_id,
        )
        if base_revision.content_sha256 != base_sha256:
            raise ValidationError("Draft base hash does not match revision")
        metadata = {"editor_state": editor_state or {}}
        path = self.draft_store.current_draft_path(topic, artifact_ref)
        if path.exists():
            if expected_current_content_sha256 is None:
                raise ArtifactConflictError(
                    "expected_current_content_sha256 is required for an existing draft"
                )
            return self.save_draft(
                topic,
                artifact_ref,
                content,
                expected_current_content_sha256=expected_current_content_sha256,
                metadata=metadata,
                updated_by=updated_by,
            )
        return self.create_draft_from_revision(
            topic,
            artifact_ref,
            base_revision_id,
            content=content,
            metadata=metadata,
            updated_by=updated_by,
        )

    def get_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactDraft:
        return self.draft_store.load_current_draft(topic, artifact_ref)

    load_current_draft = get_current_draft

    def restore_revision_as_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None = None,
        restored_by: str = "user",
    ) -> ArtifactDraft:
        source = self.revision_store.load_revision(
            topic,
            artifact_ref,
            revision_id,
        )
        path = self.draft_store.current_draft_path(topic, artifact_ref)
        if not path.exists():
            return self.create_draft_from_revision(
                topic,
                artifact_ref,
                revision_id,
                metadata={"restored_from_revision_id": revision_id},
                updated_by=restored_by,
            )
        if expected_current_content_sha256 is None:
            raise ArtifactConflictError(
                "expected_current_content_sha256 is required to replace a draft"
            )
        current = self.get_current_draft(topic, artifact_ref)
        restored = self._build_draft(
            topic,
            artifact_ref,
            base_revision_id=source.revision_id,
            base_content_sha256=source.content_sha256,
            content=source.content,
            validation_state=DraftValidationState.UNCHECKED,
            metadata=_with_actor(
                {"restored_from_revision_id": revision_id},
                restored_by,
            ),
        )
        self.draft_store.compare_and_swap_current_draft(
            topic,
            restored,
            expected_content_sha256=expected_current_content_sha256,
        )
        self._record_saved(topic, artifact_ref, restored, restored_by)
        return restored

    def mark_stale(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        reason: str,
        upstream: ArtifactRef,
        upstream_revision_id: str,
    ) -> ArtifactDraft | None:
        path = self.draft_store.current_draft_path(topic, artifact_ref)
        if not path.exists():
            return None
        current = self.get_current_draft(topic, artifact_ref)
        metadata = dict(current.metadata)
        metadata.update(
            {
                "stale_reason": reason,
                "stale_upstream": upstream.to_dict(),
                "stale_upstream_revision_id": upstream_revision_id,
            }
        )
        stale = replace(
            current,
            updated_at=_format_timestamp(self.clock()),
            validation_state=DraftValidationState.STALE,
            metadata=metadata,
        )
        self.draft_store.compare_and_swap_current_draft(
            topic,
            stale,
            expected_content_sha256=current.current_content_sha256,
        )
        return stale

    def _build_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        *,
        base_revision_id: str,
        base_content_sha256: str,
        content: Any,
        validation_state: DraftValidationState,
        metadata: dict[str, Any],
    ) -> ArtifactDraft:
        return ArtifactDraft(
            topic_id=topic,
            artifact_ref=artifact_ref,
            draft_id=DRAFT_CURRENT_ID,
            base_revision_id=base_revision_id,
            base_content_sha256=base_content_sha256,
            current_content_sha256=calculate_content_sha256(content),
            updated_at=_format_timestamp(self.clock()),
            content=content,
            validation_state=validation_state,
            metadata=metadata,
        )

    def _record_saved(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        draft: ArtifactDraft,
        actor: str,
    ) -> None:
        self.provenance_service.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_draft_saved",
            actor=actor,
            from_id=draft.base_revision_id,
            to_id=draft.draft_id,
            metadata={"content_sha256": draft.current_content_sha256},
        )


def _with_actor(
    metadata: dict[str, Any] | None,
    actor: str,
) -> dict[str, Any]:
    result = dict(metadata or {})
    result["updated_by"] = actor
    return result


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
