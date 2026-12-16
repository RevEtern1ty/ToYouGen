"""Compare workspace content across drafts and saved revisions."""

from __future__ import annotations

from pathlib import Path

from core.application.workspace.artifact_editor import (
    ArtifactEditorService,
    artifact_ref_from_api,
)
from core.application.workspace.dtos import CompareResultDTO
from core.domain.artifacts.revision import ArtifactRef


class ArtifactCompareService:
    def __init__(
        self,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
    ) -> None:
        self.editor = editor or ArtifactEditorService(output_dir)

    def compare(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
        left_revision_id: str,
        right_revision_id: str,
    ) -> CompareResultDTO:
        return self.editor.compare(
            topic_id,
            artifact_ref,
            left_revision_id,
            right_revision_id,
        )

    def compare_from_api(
        self,
        topic_id: str,
        artifact_kind: str,
        artifact_id: str,
        left_revision_id: str,
        right_revision_id: str,
    ) -> CompareResultDTO:
        return self.compare(
            topic_id,
            artifact_ref_from_api(artifact_kind, artifact_id),
            left_revision_id,
            right_revision_id,
        )
