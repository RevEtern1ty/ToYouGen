"""Identify immutable content revisions and the artifacts they belong to."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from core.domain.artifacts.errors import (
    ArtifactIntegrityError,
    UnsupportedArtifactSchemaError,
)


SCHEMA_VERSION = 1
_TOPIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ARTIFACT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class ArtifactKind(str, Enum):
    OUTLINE = "outline"
    SCENE_PLAN = "scene_plan"
    SCENES = "scene_plan"
    SCENE = "scene"
    SCENE_SCRIPT = "scene_script"
    FINAL_SCRIPT = "final_script"


class ArtifactSource(str, Enum):
    GENERATED = "generated"
    MANUAL_EDIT = "manual_edit"
    RESTORED = "restored"
    MIGRATED = "migrated"


RevisionSource = ArtifactSource


class ArtifactStatus(str, Enum):
    CREATED = "created"
    GENERATED = "generated"
    APPROVED = "approved"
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
        requires_item_id = self.kind in {
            ArtifactKind.SCENE,
            ArtifactKind.SCENE_SCRIPT,
        }
        if requires_item_id and self.item_id is None:
            raise ValueError(f"{self.kind.value} requires an artifact item_id")
        if not requires_item_id and self.item_id is not None:
            raise ValueError(f"{self.kind.value} does not accept an artifact item_id")
        if self.item_id is not None and not _ARTIFACT_ID_RE.fullmatch(self.item_id):
            raise ValueError("artifact item_id is not storage-safe")

    @property
    def artifact_id(self) -> str:
        return self.item_id or self.kind.value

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

    @classmethod
    def from_parts(cls, artifact_kind: str, artifact_id: str) -> "ArtifactRef":
        kind = ArtifactKind(artifact_kind)
        item_id = (
            artifact_id
            if kind in {ArtifactKind.SCENE, ArtifactKind.SCENE_SCRIPT}
            else None
        )
        ref = cls(kind=kind, item_id=item_id)
        if ref.artifact_id != artifact_id:
            raise ArtifactIntegrityError(
                f"artifact_id does not match artifact_kind: {artifact_id}"
            )
        return ref


@dataclass(frozen=True)
class RevisionMetadata:
    generation_run_id: str | None = None
    prompt_revision_id: str | None = None
    provider: str | None = None
    model: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in (
            "generation_run_id",
            "prompt_revision_id",
            "provider",
            "model",
        ):
            _validate_optional_string(getattr(self, field_name), field_name)
        if not isinstance(self.attributes, dict):
            raise TypeError("attributes must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "generation_run_id": self.generation_run_id,
            "prompt_revision_id": self.prompt_revision_id,
            "provider": self.provider,
            "model": self.model,
            "attributes": dict(self.attributes),
        }


@dataclass(frozen=True)
class ArtifactContentReference:
    revision_id: str
    content_sha256: str

    def __post_init__(self) -> None:
        _validate_storage_id(self.revision_id, "revision_id")
        _validate_sha256(self.content_sha256, "content_sha256")

    def to_dict(self) -> dict[str, str]:
        return {
            "revision_id": self.revision_id,
            "content_sha256": self.content_sha256,
        }


@dataclass(frozen=True)
class ArtifactRevision:
    revision_id: str
    topic_id: str
    artifact_ref: ArtifactRef
    source: ArtifactSource
    created_at: str
    content_sha256: str
    content: Any
    parent_revision_id: str | None = None
    generation_run_id: str | None = None
    prompt_revision_id: str | None = None
    provider: str | None = None
    model: str | None = None
    status: ArtifactStatus = ArtifactStatus.CREATED
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "topic_id", _validate_topic_id(self.topic_id))
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(self, "source", ArtifactSource(self.source))
        object.__setattr__(self, "status", ArtifactStatus(self.status))
        _validate_schema_version(self.schema_version)
        _validate_storage_id(self.revision_id, "revision_id")
        if self.parent_revision_id is not None:
            _validate_storage_id(self.parent_revision_id, "parent_revision_id")
        for field_name in (
            "generation_run_id",
            "prompt_revision_id",
            "provider",
            "model",
        ):
            _validate_optional_string(getattr(self, field_name), field_name)
        _validate_utc_timestamp(self.created_at, "created_at")
        _validate_sha256(self.content_sha256, "content_sha256")
        if calculate_content_sha256(self.content) != self.content_sha256:
            raise ArtifactIntegrityError("revision content hash does not match content")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    @property
    def artifact_kind(self) -> ArtifactKind:
        return self.artifact_ref.kind

    @property
    def artifact_id(self) -> str:
        return self.artifact_ref.artifact_id

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision_id": self.revision_id,
            "topic_id": self.topic_id,
            "artifact_kind": self.artifact_kind.value,
            "artifact_id": self.artifact_id,
            "source": self.source.value,
            "parent_revision_id": self.parent_revision_id,
            "created_at": self.created_at,
            "content_sha256": self.content_sha256,
            "generation_run_id": self.generation_run_id,
            "prompt_revision_id": self.prompt_revision_id,
            "provider": self.provider,
            "model": self.model,
            "status": self.status.value,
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
                "topic_id",
                "artifact_kind",
                "artifact_id",
                "source",
                "parent_revision_id",
                "created_at",
                "content_sha256",
                "generation_run_id",
                "prompt_revision_id",
                "provider",
                "model",
                "status",
                "metadata",
                "content",
            },
            "artifact revision",
        )
        _validate_schema_version(data.get("schema_version"))
        artifact_ref = ArtifactRef.from_parts(
            _as_str(data.get("artifact_kind")),
            _as_str(data.get("artifact_id")),
        )
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            revision_id=_as_str(data.get("revision_id")),
            topic_id=_as_str(data.get("topic_id")),
            artifact_ref=artifact_ref,
            source=ArtifactSource(_as_str(data.get("source"))),
            parent_revision_id=_as_optional_str(data.get("parent_revision_id")),
            created_at=_as_str(data.get("created_at")),
            content_sha256=_as_str(data.get("content_sha256")),
            generation_run_id=_as_optional_str(data.get("generation_run_id")),
            prompt_revision_id=_as_optional_str(data.get("prompt_revision_id")),
            provider=_as_optional_str(data.get("provider")),
            model=_as_optional_str(data.get("model")),
            status=ArtifactStatus(_as_str(data.get("status"))),
            metadata=_as_dict(data.get("metadata"), default={}),
            content=data.get("content"),
        )


def calculate_content_sha256(content: Any) -> str:
    try:
        payload = json.dumps(
            content,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ArtifactIntegrityError(
            f"artifact content must be JSON serializable: {exc}"
        ) from exc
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


def _as_int(value: Any) -> int:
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


def _validate_schema_version(value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnsupportedArtifactSchemaError("schema_version must be an integer")
    if value != SCHEMA_VERSION:
        raise UnsupportedArtifactSchemaError(
            f"unsupported artifact schema_version: {value}"
        )


def _validate_topic_id(value: Any) -> str:
    if not isinstance(value, str) or not _TOPIC_ID_RE.fullmatch(value):
        raise ArtifactIntegrityError("topic_id is not storage-safe")
    return value


def _validate_storage_id(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _ARTIFACT_ID_RE.fullmatch(value):
        raise ArtifactIntegrityError(f"{field_name} is not storage-safe")
    return value


def _validate_optional_string(value: Any, field_name: str) -> None:
    if value is not None and (not isinstance(value, str) or not value):
        raise ArtifactIntegrityError(
            f"{field_name} must be a non-empty string or null"
        )


def _validate_sha256(value: str, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ArtifactIntegrityError(f"{field_name} must be a lowercase SHA-256")


def _validate_utc_timestamp(value: str, field_name: str) -> None:
    _require_non_empty_string(value, field_name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ArtifactIntegrityError(f"{field_name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ArtifactIntegrityError(f"{field_name} must use UTC")


def _reject_unknown_fields(
    data: dict[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    if not isinstance(data, dict):
        raise TypeError(f"{label} must be an object")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ArtifactIntegrityError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )
