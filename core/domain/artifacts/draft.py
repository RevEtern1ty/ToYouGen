"""Track editable content and its validation state."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.domain.artifacts.errors import ArtifactIntegrityError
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
    calculate_content_sha256,
)


DRAFT_CURRENT_ID = "draft_current"


class DraftValidationState(str, Enum):
    UNCHECKED = "unchecked"
    VALID = "valid"
    INVALID = "invalid"
    STALE = "stale"


@dataclass(frozen=True)
class ArtifactDraft:
    topic_id: str
    artifact_ref: ArtifactRef
    draft_id: str
    base_revision_id: str
    base_content_sha256: str
    current_content_sha256: str
    updated_at: str
    content: Any
    validation_state: DraftValidationState = DraftValidationState.UNCHECKED
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "topic_id", _validate_topic_id(self.topic_id))
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(
            self,
            "validation_state",
            DraftValidationState(self.validation_state),
        )
        _validate_schema_version(self.schema_version)
        _validate_storage_id(self.draft_id, "draft_id")
        _validate_storage_id(self.base_revision_id, "base_revision_id")
        _validate_sha256(self.base_content_sha256, "base_content_sha256")
        _validate_sha256(self.current_content_sha256, "current_content_sha256")
        _validate_utc_timestamp(self.updated_at, "updated_at")
        if calculate_content_sha256(self.content) != self.current_content_sha256:
            raise ArtifactIntegrityError("draft content hash does not match content")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    @property
    def artifact_kind(self) -> ArtifactKind:
        return self.artifact_ref.kind

    @property
    def artifact_id(self) -> str:
        return self.artifact_ref.artifact_id

    @property
    def base_sha256(self) -> str:
        return self.base_content_sha256

    @property
    def is_stale(self) -> bool:
        return self.validation_state == DraftValidationState.STALE

    @property
    def editor_state(self) -> dict[str, Any]:
        value = self.metadata.get("editor_state", {})
        return dict(value) if isinstance(value, dict) else {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "artifact_kind": self.artifact_kind.value,
            "artifact_id": self.artifact_id,
            "draft_id": self.draft_id,
            "base_revision_id": self.base_revision_id,
            "base_content_sha256": self.base_content_sha256,
            "current_content_sha256": self.current_content_sha256,
            "updated_at": self.updated_at,
            "content": self.content,
            "validation_state": self.validation_state.value,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ArtifactDraft":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "topic_id",
                "artifact_kind",
                "artifact_id",
                "draft_id",
                "base_revision_id",
                "base_content_sha256",
                "current_content_sha256",
                "updated_at",
                "content",
                "validation_state",
                "metadata",
            },
            "artifact draft",
        )
        _validate_schema_version(data.get("schema_version"))
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            topic_id=_as_str(data.get("topic_id")),
            artifact_ref=ArtifactRef.from_parts(
                _as_str(data.get("artifact_kind")),
                _as_str(data.get("artifact_id")),
            ),
            draft_id=_as_str(data.get("draft_id")),
            base_revision_id=_as_str(data.get("base_revision_id")),
            base_content_sha256=_as_str(data.get("base_content_sha256")),
            current_content_sha256=_as_str(data.get("current_content_sha256")),
            updated_at=_as_str(data.get("updated_at")),
            content=data.get("content"),
            validation_state=DraftValidationState(
                _as_str(data.get("validation_state"))
            ),
            metadata=_as_dict(data.get("metadata"), default={}),
        )


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
