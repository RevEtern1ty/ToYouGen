"""Identify the approved content and the source of each approval."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.domain.artifacts.revision import (
    SCHEMA_VERSION,
    ArtifactKind,
    ArtifactRef,
    _as_dict,
    _as_int,
    _as_str,
    _reject_unknown_fields,
    _validate_schema_version,
    _validate_sha256,
    _validate_storage_id,
    _validate_topic_id,
    _validate_utc_timestamp,
)


class ApprovalSource(str, Enum):
    USER = "user"
    MIGRATION = "migration"
    RESTORE = "restore"
    SYSTEM = "system"


class ApprovalTargetKind(str, Enum):
    REVISION = "revision"


@dataclass(frozen=True)
class ApprovalPointer:
    topic_id: str
    artifact_ref: ArtifactRef
    approved_revision_id: str
    approved_content_sha256: str
    approved_at: str
    approval_source: ApprovalSource = ApprovalSource.USER
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "topic_id", _validate_topic_id(self.topic_id))
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(
            self,
            "approval_source",
            ApprovalSource(self.approval_source),
        )
        _validate_schema_version(self.schema_version)
        _validate_sha256(self.approved_content_sha256, "approved_content_sha256")
        _validate_utc_timestamp(self.approved_at, "approved_at")
        _validate_storage_id(
            self.approved_revision_id,
            "approved_revision_id",
        )
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    @property
    def artifact_kind(self) -> ArtifactKind:
        return self.artifact_ref.kind

    @property
    def artifact_id(self) -> str:
        return self.artifact_ref.artifact_id

    @property
    def approved_target_kind(self) -> ApprovalTargetKind:
        return ApprovalTargetKind.REVISION

    @property
    def approved_target_id(self) -> str:
        return self.approved_revision_id

    @property
    def approved_by(self) -> str:
        return str(self.metadata.get("approved_by") or self.approval_source.value)

    @property
    def comment(self) -> str | None:
        value = self.metadata.get("comment")
        return value if isinstance(value, str) else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "artifact_kind": self.artifact_kind.value,
            "artifact_id": self.artifact_id,
            "approved_revision_id": self.approved_revision_id,
            "approved_content_sha256": self.approved_content_sha256,
            "approved_at": self.approved_at,
            "approval_source": self.approval_source.value,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ApprovalPointer":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "topic_id",
                "artifact_kind",
                "artifact_id",
                "approved_revision_id",
                "approved_content_sha256",
                "approved_at",
                "approval_source",
                "metadata",
            },
            "approval pointer",
        )
        _validate_schema_version(data.get("schema_version"))
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            topic_id=_as_str(data.get("topic_id")),
            artifact_ref=ArtifactRef.from_parts(
                _as_str(data.get("artifact_kind")),
                _as_str(data.get("artifact_id")),
            ),
            approved_revision_id=_as_str(data.get("approved_revision_id")),
            approved_content_sha256=_as_str(
                data.get("approved_content_sha256")
            ),
            approved_at=_as_str(data.get("approved_at")),
            approval_source=ApprovalSource(_as_str(data.get("approval_source"))),
            metadata=_as_dict(data.get("metadata"), default={}),
        )


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
