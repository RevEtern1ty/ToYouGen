"""Edit the outline while retaining its revision history."""

from __future__ import annotations

from pathlib import Path

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.dtos import (
    ApprovalRequest,
    ApprovalResult,
    DraftSaveRequest,
    DraftSaveResult,
    OutlineDTO,
    RevisionSummaryDTO,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.production.content.text_generation.models import OutlineDocument
from core.production.content.text_generation.validators import validate_outline
from exceptions.validation import ValidationError


class OutlineEditorService:
    def __init__(
        self,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
    ) -> None:
        self.editor = editor or ArtifactEditorService(output_dir)
        self.compatibility = ArtifactCompatibilityService(
            self.editor.output_dir,
            self.editor.resolution_service,
        )
        self.artifact_ref = ArtifactRef(ArtifactKind.OUTLINE)

    def get_outline(self, topic_id: str) -> OutlineDTO:
        state = self.editor.get_state(
            topic_id,
            self.artifact_ref,
            allow_missing=True,
        )
        content = state.content
        if content is not None and not isinstance(content, dict):
            raise ValidationError("outline content must be an object")
        return OutlineDTO(
            topic_id=topic_id,
            outline=dict(content) if content is not None else None,
            summary=self.editor.summary_from_state(state),
        )

    def save_outline_draft(
        self,
        topic_id: str,
        request: DraftSaveRequest,
    ) -> DraftSaveResult:
        return self.editor.save_draft(
            topic_id,
            self.artifact_ref,
            request,
            validate_content=lambda content: _validate_outline_content(
                topic_id,
                content,
            ),
        )

    def approve_outline(
        self,
        topic_id: str,
        request: ApprovalRequest,
    ) -> ApprovalResult:
        result = self.editor.approve(
            topic_id,
            self.artifact_ref,
            request,
        )
        self.compatibility.materialize_active(topic_id, self.artifact_ref)
        return result

    def list_outline_revisions(
        self,
        topic_id: str,
    ) -> list[RevisionSummaryDTO]:
        return self.editor.list_revisions(topic_id, self.artifact_ref)

    def restore_outline_revision(
        self,
        topic_id: str,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None,
        restored_by: str = "workspace",
    ) -> DraftSaveResult:
        return self.editor.restore_revision(
            topic_id,
            self.artifact_ref,
            revision_id,
            expected_current_content_sha256=(
                expected_current_content_sha256
            ),
            restored_by=restored_by,
        )


def _validate_outline_content(
    topic_id: str,
    content: object,
) -> dict:
    if not isinstance(content, dict):
        raise ValidationError("outline content must be an object")
    try:
        outline = OutlineDocument.from_dict(content)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"invalid outline content: {exc}") from exc
    validate_outline(outline, expected_topic=topic_id)
    return outline.to_dict()
