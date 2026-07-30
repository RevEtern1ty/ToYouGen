from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.domain.artifacts.revision import (
    SCHEMA_VERSION,
    ArtifactRef,
    _as_dict,
    _as_optional_str,
    _as_str,
    _reject_unknown_fields,
    _require_non_empty_string,
)


class ApprovalTargetKind(str, Enum):
    REVISION = "revision"
    DRAFT = "draft"


@dataclass(frozen=True)
class ApprovalPointer:
    artifact_ref: ArtifactRef
    approved_target_kind: ApprovalTargetKind
    approved_target_id: str
    approved_at: str
    approved_by: str = "user"
    comment: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(
            self,
            "approved_target_kind",
            ApprovalTargetKind(self.approved_target_kind),
        )
        _require_non_empty_string(self.approved_target_id, "approved_target_id")
        _require_non_empty_string(self.approved_at, "approved_at")
        _require_non_empty_string(self.approved_by, "approved_by")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "artifact_ref": self.artifact_ref.to_dict(),
            "approved_target_kind": self.approved_target_kind.value,
            "approved_target_id": self.approved_target_id,
            "approved_at": self.approved_at,
            "approved_by": self.approved_by,
            "comment": self.comment,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ApprovalPointer":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "artifact_ref",
                "approved_target_kind",
                "approved_target_id",
                "approved_at",
                "approved_by",
                "comment",
                "metadata",
            },
            "approval pointer",
        )
        return cls(
            schema_version=data.get("schema_version", SCHEMA_VERSION),
            artifact_ref=ArtifactRef.from_dict(_as_dict(data.get("artifact_ref"))),
            approved_target_kind=ApprovalTargetKind(
                _as_str(data.get("approved_target_kind"))
            ),
            approved_target_id=_as_str(data.get("approved_target_id")),
            approved_at=_as_str(data.get("approved_at")),
            approved_by=_as_str(data.get("approved_by")),
            comment=_as_optional_str(data.get("comment")),
            metadata=_as_dict(data.get("metadata"), default={}),
        )


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
