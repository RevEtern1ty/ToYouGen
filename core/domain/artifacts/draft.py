from __future__ import annotations

from dataclasses import dataclass, field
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


DRAFT_CURRENT_ID = "draft_current"


@dataclass(frozen=True)
class ArtifactDraft:
    draft_id: str
    artifact_ref: ArtifactRef
    base_revision_id: str
    base_sha256: str
    updated_at: str
    updated_by: str
    is_stale: bool
    content: Any
    editor_state: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        _require_non_empty_string(self.draft_id, "draft_id")
        _require_non_empty_string(self.base_revision_id, "base_revision_id")
        _require_non_empty_string(self.base_sha256, "base_sha256")
        _require_non_empty_string(self.updated_at, "updated_at")
        _require_non_empty_string(self.updated_by, "updated_by")
        if not isinstance(self.is_stale, bool):
            raise TypeError("is_stale must be a boolean")
        if not isinstance(self.editor_state, dict):
            raise TypeError("editor_state must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "draft_id": self.draft_id,
            "artifact_ref": self.artifact_ref.to_dict(),
            "base_revision_id": self.base_revision_id,
            "base_sha256": self.base_sha256,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
            "is_stale": self.is_stale,
            "content": self.content,
            "editor_state": dict(self.editor_state),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ArtifactDraft":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "draft_id",
                "artifact_ref",
                "base_revision_id",
                "base_sha256",
                "updated_at",
                "updated_by",
                "is_stale",
                "content",
                "editor_state",
            },
            "artifact draft",
        )
        return cls(
            schema_version=data.get("schema_version", SCHEMA_VERSION),
            draft_id=_as_str(data.get("draft_id")),
            artifact_ref=ArtifactRef.from_dict(_as_dict(data.get("artifact_ref"))),
            base_revision_id=_as_str(data.get("base_revision_id")),
            base_sha256=_as_str(data.get("base_sha256")),
            updated_at=_as_str(data.get("updated_at")),
            updated_by=_as_str(data.get("updated_by")),
            is_stale=_as_bool(data.get("is_stale")),
            content=data.get("content"),
            editor_state=_as_dict(data.get("editor_state"), default={}),
        )


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")


def _as_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise TypeError("expected boolean")
    return value
