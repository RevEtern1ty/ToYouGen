from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from typing import Any

from core.application.artifacts.draft_service import ArtifactDraftService
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ArtifactRevisionSummary:
    revision_id: str
    parent_revision_id: str | None
    content_sha256: str
    source: str
    status: str
    created_at: str

    @classmethod
    def from_revision(cls, revision: ArtifactRevision) -> "ArtifactRevisionSummary":
        return cls(
            revision_id=revision.revision_id,
            parent_revision_id=revision.parent_revision_id,
            content_sha256=revision.content_sha256,
            source=revision.source.value,
            status=revision.status.value,
            created_at=revision.created_at,
        )

    def to_dict(self) -> dict[str, str | None]:
        return {
            "revision_id": self.revision_id,
            "parent_revision_id": self.parent_revision_id,
            "content_sha256": self.content_sha256,
            "source": self.source,
            "status": self.status,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class ArtifactRevisionCompareResult:
    artifact_ref: ArtifactRef
    left: ArtifactRevisionSummary
    right: ArtifactRevisionSummary
    changed: bool
    diff_format: str
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "changed": self.changed,
            "diff_format": self.diff_format,
            "diff": self.diff,
        }


class ArtifactHistoryService:
    def __init__(
        self,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        draft_service: ArtifactDraftService | None = None,
    ) -> None:
        self.revision_store = revision_store or RevisionStore()
        self.draft_store = draft_store or DraftStore(self.revision_store.output_dir)
        self.draft_service = draft_service or ArtifactDraftService(
            self.draft_store,
            self.revision_store,
        )

    def list_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRevisionSummary]:
        return [
            ArtifactRevisionSummary.from_revision(revision)
            for revision in self.revision_store.list_revisions(topic, artifact_ref)
        ]

    def compare_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        left_revision_id: str,
        right_revision_id: str,
    ) -> ArtifactRevisionCompareResult:
        if not left_revision_id or not right_revision_id:
            raise ValidationError("compare requires left and right revision ids")
        left = self.revision_store.load_revision(
            topic,
            artifact_ref,
            left_revision_id,
        )
        right = self.revision_store.load_revision(
            topic,
            artifact_ref,
            right_revision_id,
        )
        diff = difflib.unified_diff(
            _content_lines(left.content),
            _content_lines(right.content),
            fromfile=left.revision_id,
            tofile=right.revision_id,
            lineterm="",
        )
        return ArtifactRevisionCompareResult(
            artifact_ref=artifact_ref,
            left=ArtifactRevisionSummary.from_revision(left),
            right=ArtifactRevisionSummary.from_revision(right),
            changed=left.content_sha256 != right.content_sha256,
            diff_format="unified",
            diff="\n".join(diff),
        )

    def restore_revision_as_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None = None,
        restored_by: str = "user",
    ) -> ArtifactDraft:
        return self.draft_service.restore_revision_as_draft(
            topic,
            artifact_ref,
            revision_id,
            expected_current_content_sha256=expected_current_content_sha256,
            restored_by=restored_by,
        )


def _content_lines(content: Any) -> list[str]:
    if isinstance(content, str):
        return content.splitlines()
    return json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).splitlines()
