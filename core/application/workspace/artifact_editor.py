"""Resolve editor state and save changes against the expected artifact version."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.history_service import ArtifactHistoryService
from core.application.artifacts.resolution_service import (
    ArtifactResolutionService,
)
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.topic.validation import validate_topic_id
from core.application.workspace.dtos import (
    ApprovalRequest,
    ApprovalResult,
    ArtifactSummaryDTO,
    CompareResultDTO,
    DraftSaveRequest,
    DraftSaveResult,
    RevisionSummaryDTO,
)
from core.domain.artifacts.approval import ApprovalPointer
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.errors import ArtifactConflictError, ArtifactNotAvailableError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


ContentValidator = Callable[[Any], Any]


@dataclass(frozen=True)
class ArtifactEditorState:
    artifact_ref: ArtifactRef
    content: Any | None
    content_sha256: str | None
    active_source: str
    target_id: str | None
    draft: ArtifactDraft | None
    approval: ApprovalPointer | None
    revision_count: int


class ArtifactEditorService:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.revision_store = RevisionStore(self.output_dir)
        self.draft_store = DraftStore(self.output_dir)
        self.approval_store = ApprovalStore(self.output_dir)
        self.revision_service = ArtifactRevisionService(self.revision_store)
        self.draft_service = ArtifactDraftService(
            self.draft_store,
            self.revision_store,
            approval_store=self.approval_store,
        )
        self.approval_service = ApprovalService(
            self.approval_store,
            self.revision_store,
            self.draft_store,
            revision_service=self.revision_service,
            draft_service=self.draft_service,
        )
        self.resolution_service = ArtifactResolutionService(
            self.output_dir,
            self.revision_store,
            self.approval_store,
        )
        self.history_service = ArtifactHistoryService(
            self.revision_store,
            self.draft_store,
            self.draft_service,
        )

    def get_state(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        *,
        allow_missing: bool = False,
    ) -> ArtifactEditorState:
        topic_id = validate_topic_id(topic_id)
        revisions = self.revision_store.list_revisions(
            topic_id,
            artifact_ref,
        )
        approval = self._load_approval(topic_id, artifact_ref)
        draft = self.draft_service.refresh_stale_state(
            topic_id,
            artifact_ref,
        )
        if draft is not None:
            return ArtifactEditorState(
                artifact_ref=artifact_ref,
                content=draft.content,
                content_sha256=draft.current_content_sha256,
                active_source="draft",
                target_id=draft.draft_id,
                draft=draft,
                approval=approval,
                revision_count=len(revisions),
            )

        if approval is not None:
            revision = next(
                (
                    item
                    for item in revisions
                    if item.revision_id == approval.approved_revision_id
                ),
                None,
            )
            if revision is None:
                revision = self.revision_store.load_revision(
                    topic_id,
                    artifact_ref,
                    approval.approved_revision_id,
                )
            if revision.content_sha256 != approval.approved_content_sha256:
                raise ValidationError(
                    "approved content hash does not match the referenced revision"
                )
            content = revision.content
            content_sha256 = revision.content_sha256
            source = "approved"
            target_id = revision.revision_id
        elif revisions:
            revision = revisions[-1]
            content = revision.content
            content_sha256 = revision.content_sha256
            source = "revision"
            target_id = revision.revision_id
        else:
            try:
                resolved = self.resolution_service.resolve(
                    topic_id,
                    artifact_ref,
                    allow_legacy_fallback=True,
                    allow_stale_approval=True,
                )
            except ArtifactNotAvailableError:
                if allow_missing:
                    return ArtifactEditorState(
                        artifact_ref=artifact_ref,
                        content=None,
                        content_sha256=None,
                        active_source="missing",
                        target_id=None,
                        draft=None,
                        approval=approval,
                        revision_count=0,
                    )
                raise
            content = resolved.content
            content_sha256 = resolved.content_sha256
            source = "legacy"
            target_id = resolved.target_id
        return ArtifactEditorState(
            artifact_ref=artifact_ref,
            content=content,
            content_sha256=content_sha256,
            active_source=source,
            target_id=target_id,
            draft=None,
            approval=approval,
            revision_count=len(revisions),
        )

    def get_summary(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        *,
        allow_missing: bool = False,
    ) -> ArtifactSummaryDTO:
        return self.summary_from_state(
            self.get_state(
                topic_id,
                artifact_ref,
                allow_missing=allow_missing,
            )
        )

    def summary_from_state(
        self,
        state: ArtifactEditorState,
    ) -> ArtifactSummaryDTO:
        draft = state.draft
        approval = state.approval
        return ArtifactSummaryDTO(
            artifact_kind=state.artifact_ref.kind.value,
            artifact_id=state.artifact_ref.artifact_id,
            available=state.content is not None,
            active_source=state.active_source,
            active_target_id=state.target_id,
            content_sha256=state.content_sha256,
            revision_count=state.revision_count,
            draft_exists=draft is not None,
            draft_content_sha256=(
                draft.current_content_sha256 if draft is not None else None
            ),
            draft_validation_state=(
                draft.validation_state.value if draft is not None else None
            ),
            draft_stale=bool(draft and draft.is_stale),
            draft_stale_reason=(
                _stale_reason(draft.metadata)
                if draft is not None and draft.is_stale
                else None
            ),
            draft_stale_source_revision_id=(
                _stale_source_revision(draft.metadata)
                if draft is not None and draft.is_stale
                else None
            ),
            approved_revision_id=(
                approval.approved_revision_id
                if approval is not None
                else None
            ),
            approved_content_sha256=(
                approval.approved_content_sha256
                if approval is not None
                else None
            ),
            approval_stale=bool(
                approval and approval.metadata.get("is_stale")
            ),
            approval_stale_reason=(
                _stale_reason(approval.metadata)
                if approval is not None
                and approval.metadata.get("is_stale")
                else None
            ),
            approval_stale_source_revision_id=(
                _stale_source_revision(approval.metadata)
                if approval is not None
                and approval.metadata.get("is_stale")
                else None
            ),
        )

    def save_draft(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        request: DraftSaveRequest,
        *,
        validate_content: ContentValidator,
        metadata: dict[str, Any] | None = None,
    ) -> DraftSaveResult:
        topic_id = validate_topic_id(topic_id)
        content = validate_content(request.content)
        state = self.get_state(topic_id, artifact_ref)
        if state.content_sha256 != request.expected_content_sha256:
            raise ArtifactConflictError(
                "artifact changed since it was loaded"
            )

        if state.draft is not None:
            self._validate_requested_base(request, state.draft)
            draft = self.draft_service.save_draft(
                topic_id,
                artifact_ref,
                content,
                expected_current_content_sha256=(
                    request.expected_content_sha256
                ),
                metadata={
                    "editor_state": request.editor_state,
                    **dict(metadata or {}),
                },
                updated_by=request.updated_by,
            )
        else:
            base_revision_id, base_sha256 = self._editable_base(
                topic_id,
                artifact_ref,
                state,
            )
            if (
                request.base_revision_id is not None
                and request.base_revision_id != base_revision_id
            ):
                raise ArtifactConflictError(
                    "base revision changed since it was loaded"
                )
            if (
                request.base_content_sha256 is not None
                and request.base_content_sha256 != base_sha256
            ):
                raise ArtifactConflictError(
                    "base content changed since it was loaded"
                )
            draft = self.draft_service.create_draft_from_revision(
                topic_id,
                artifact_ref,
                base_revision_id,
                content=content,
                metadata={
                    "editor_state": request.editor_state,
                    **dict(metadata or {}),
                },
                updated_by=request.updated_by,
            )

        summary = self.get_summary(topic_id, artifact_ref)
        return DraftSaveResult.from_draft(draft, summary)

    def approve(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        request: ApprovalRequest,
    ) -> ApprovalResult:
        topic_id = validate_topic_id(topic_id)
        if request.revision_id is not None:
            approval = self.approval_service.approve_revision(
                topic_id,
                artifact_ref,
                request.revision_id,
                approved_by=request.approved_by,
                comment=request.comment,
            )
        else:
            if request.expected_current_content_sha256 is None:
                raise ArtifactConflictError(
                    "expected_current_content_sha256 is required "
                    "to approve a draft"
                )
            approval = self.approval_service.approve_draft(
                topic_id,
                artifact_ref,
                expected_current_content_sha256=(
                    request.expected_current_content_sha256
                ),
                approved_by=request.approved_by,
                comment=request.comment,
            )
        return ApprovalResult.from_approval(
            approval,
            self.get_summary(topic_id, artifact_ref),
        )

    def list_revisions(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> list[RevisionSummaryDTO]:
        topic_id = validate_topic_id(topic_id)
        return [
            RevisionSummaryDTO.from_revision(revision)
            for revision in self.revision_store.list_revisions(
                topic_id,
                artifact_ref,
            )
        ]

    def restore_revision(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None,
        restored_by: str = "workspace",
    ) -> DraftSaveResult:
        topic_id = validate_topic_id(topic_id)
        current_path = self.draft_store.current_draft_path(
            topic_id,
            artifact_ref,
        )
        if current_path.exists() and expected_current_content_sha256 is None:
            raise ArtifactConflictError(
                "expected_current_content_sha256 is required "
                "to replace a draft"
            )
        draft = self.history_service.restore_revision_as_draft(
            topic_id,
            artifact_ref,
            revision_id,
            expected_current_content_sha256=(
                expected_current_content_sha256
            ),
            restored_by=restored_by,
        )
        return DraftSaveResult.from_draft(
            draft,
            self.get_summary(topic_id, artifact_ref),
        )

    def compare(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        left_revision_id: str,
        right_revision_id: str,
    ) -> CompareResultDTO:
        result = self.history_service.compare_revisions(
            validate_topic_id(topic_id),
            artifact_ref,
            left_revision_id,
            right_revision_id,
        )
        left = self.revision_store.load_revision(
            topic_id,
            artifact_ref,
            left_revision_id,
        )
        right = self.revision_store.load_revision(
            topic_id,
            artifact_ref,
            right_revision_id,
        )
        return CompareResultDTO(
            artifact_ref=artifact_ref,
            left=RevisionSummaryDTO.from_revision(left),
            right=RevisionSummaryDTO.from_revision(right),
            changed=result.changed,
            diff_format=result.diff_format,
            diff=result.diff,
        )

    def _editable_base(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        state: ArtifactEditorState,
    ) -> tuple[str, str]:
        if state.active_source in {"revision", "approved"}:
            if state.target_id is None or state.content_sha256 is None:
                raise ValidationError("artifact revision identity is missing")
            return state.target_id, state.content_sha256
        if state.active_source != "legacy" or state.content is None:
            raise ValidationError(
                f"no editable base exists for {artifact_ref.kind.value}"
            )
        revision = self.revision_service.create_revision(
            topic_id,
            artifact_ref,
            state.content,
            source=ArtifactSource.MIGRATED,
            status=ArtifactStatus.MIGRATED,
            metadata={"legacy_workspace_import": True},
        )
        return revision.revision_id, revision.content_sha256

    @staticmethod
    def _validate_requested_base(
        request: DraftSaveRequest,
        draft: ArtifactDraft,
    ) -> None:
        if (
            request.base_revision_id is not None
            and request.base_revision_id != draft.base_revision_id
        ):
            raise ArtifactConflictError(
                "draft base revision changed since it was loaded"
            )
        if (
            request.base_content_sha256 is not None
            and request.base_content_sha256
            != draft.base_content_sha256
        ):
            raise ArtifactConflictError(
                "draft base content changed since it was loaded"
            )

    def _load_approval(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ) -> ApprovalPointer | None:
        path = self.approval_store.approval_path(
            topic_id,
            artifact_ref,
        )
        if not path.exists():
            return None
        return self.approval_store.load_approval(topic_id, artifact_ref)


def artifact_ref_from_api(
    artifact_kind: str,
    artifact_id: str,
) -> ArtifactRef:
    try:
        kind = ArtifactKind(artifact_kind)
        return ArtifactRef.from_parts(kind.value, artifact_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc


def _stale_reason(metadata: dict[str, Any]) -> str | None:
    value = metadata.get("stale_reason_code")
    return value if isinstance(value, str) else None


def _stale_source_revision(metadata: dict[str, Any]) -> str | None:
    value = metadata.get("stale_upstream_revision_id")
    return value if isinstance(value, str) else None
