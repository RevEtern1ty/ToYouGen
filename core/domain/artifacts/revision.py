from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


SCHEMA_VERSION = 1


class ArtifactKind(str, Enum):
    OUTLINE = "outline"
    SCENES = "scenes"
    SCENE_SCRIPT = "scene_script"
    FINAL_SCRIPT = "final_script"


class RevisionSource(str, Enum):
    GENERATED = "generated"
    MANUAL_EDIT = "manual_edit"
    RESTORED = "restored"
    MIGRATED = "migrated"


@dataclass(frozen=True)
class ArtifactRef:
    kind: ArtifactKind
    item_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", ArtifactKind(self.kind))
        if self.item_id is not None and not isinstance(self.item_id, str):
            raise TypeError("artifact item_id must be a string or None")
        if self.item_id == "":
            raise ValueError("artifact item_id must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "item_id": self.item_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ArtifactRef":
        _reject_unknown_fields(data, {"kind", "item_id"}, "artifact_ref")
        return cls(
            kind=ArtifactKind(_as_str(data.get("kind"))),
            item_id=_as_optional_str(data.get("item_id")),
        )


@dataclass(frozen=True)
class ArtifactRevision:
    revision_id: str
    artifact_ref: ArtifactRef
    source: RevisionSource
    created_at: str
    content_sha256: str
    content: Any
    parent_revision_id: str | None = None
    prompt_revision_id: str | None = None
    generation_run_id: str | None = None
    provider: str | None = None
    model: str | None = None
    status: str = "created"
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(self, "source", RevisionSource(self.source))
        _require_non_empty_string(self.revision_id, "revision_id")
        _require_non_empty_string(self.created_at, "created_at")
        _require_non_empty_string(self.content_sha256, "content_sha256")
        _require_non_empty_string(self.status, "status")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision_id": self.revision_id,
            "artifact_ref": self.artifact_ref.to_dict(),
            "source": self.source.value,
            "parent_revision_id": self.parent_revision_id,
            "created_at": self.created_at,
            "content_sha256": self.content_sha256,
            "prompt_revision_id": self.prompt_revision_id,
            "generation_run_id": self.generation_run_id,
            "provider": self.provider,
            "model": self.model,
            "status": self.status,
            "metadata": dict(self.metadata),
            "content": self.content,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ArtifactRevision":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "revision_id",
                "artifact_ref",
                "source",
                "parent_revision_id",
                "created_at",
                "content_sha256",
                "prompt_revision_id",
                "generation_run_id",
                "provider",
                "model",
                "status",
                "metadata",
                "content",
            },
            "artifact revision",
        )
        return cls(
            schema_version=_as_int(data.get("schema_version"), default=SCHEMA_VERSION),
            revision_id=_as_str(data.get("revision_id")),
            artifact_ref=ArtifactRef.from_dict(_as_dict(data.get("artifact_ref"))),
            source=RevisionSource(_as_str(data.get("source"))),
            parent_revision_id=_as_optional_str(data.get("parent_revision_id")),
            created_at=_as_str(data.get("created_at")),
            content_sha256=_as_str(data.get("content_sha256")),
            prompt_revision_id=_as_optional_str(data.get("prompt_revision_id")),
            generation_run_id=_as_optional_str(data.get("generation_run_id")),
            provider=_as_optional_str(data.get("provider")),
            model=_as_optional_str(data.get("model")),
            status=_as_str(data.get("status")),
            metadata=_as_dict(data.get("metadata"), default={}),
            content=data.get("content"),
        )


def calculate_content_sha256(content: Any) -> str:
    payload = json.dumps(
        content,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")


def _as_str(value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError("expected string")
    return value


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return _as_str(value)


def _as_int(value: Any, *, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("expected integer")
    return value


def _as_dict(value: Any, *, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if value is None and default is not None:
        return dict(default)
    if not isinstance(value, dict):
        raise TypeError("expected object")
    return value


def _require_non_empty_string(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field_name} must be a non-empty string")


def _reject_unknown_fields(
    data: dict[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"unknown {label} fields: {', '.join(unknown)}")
