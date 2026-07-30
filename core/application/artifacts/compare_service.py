from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from typing import Any

from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ArtifactRevisionSummary:
    revision_id: str
    content_sha256: str
    source: str
    created_at: str

    @classmethod
    def from_revision(cls, revision: ArtifactRevision) -> "ArtifactRevisionSummary":
        return cls(
            revision_id=revision.revision_id,
            content_sha256=revision.content_sha256,
            source=revision.source.value,
            created_at=revision.created_at,
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "revision_id": self.revision_id,
            "content_sha256": self.content_sha256,
            "source": self.source,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class ArtifactRevisionCompareResult:
    artifact_ref: ArtifactRef
    left: ArtifactRevisionSummary
    right: ArtifactRevisionSummary
    changed: bool
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "changed": self.changed,
            "diff": self.diff,
        }


class ArtifactCompareService:
    def __init__(self, revision_store: RevisionStore | None = None) -> None:
        self.revision_store = revision_store or RevisionStore()

    def compare_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        left_revision_id: str,
        right_revision_id: str,
    ) -> ArtifactRevisionCompareResult:
        if not left_revision_id or not right_revision_id:
            raise ValidationError("Compare requires left and right revision ids")

        left = self.revision_store.load_revision(topic, artifact_ref, left_revision_id)
        right = self.revision_store.load_revision(topic, artifact_ref, right_revision_id)
        left_lines = _content_lines(left.content)
        right_lines = _content_lines(right.content)
        diff_lines = list(
            difflib.unified_diff(
                left_lines,
                right_lines,
                fromfile=left.revision_id,
                tofile=right.revision_id,
                lineterm="",
            )
        )
        return ArtifactRevisionCompareResult(
            artifact_ref=artifact_ref,
            left=ArtifactRevisionSummary.from_revision(left),
            right=ArtifactRevisionSummary.from_revision(right),
            changed=left.content_sha256 != right.content_sha256,
            diff="\n".join(diff_lines),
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
