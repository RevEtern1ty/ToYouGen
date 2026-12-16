"""Identify the inputs and outputs involved in an artifact change."""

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


@dataclass(frozen=True)
class ProvenanceEvent:
    event_id: str
    event_type: str
    topic: str
    artifact_ref: ArtifactRef
    actor: str
    timestamp: str
    from_id: str | None = None
    to_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "artifact_ref", _as_artifact_ref(self.artifact_ref))
        object.__setattr__(self, "from_id", _as_optional_str(self.from_id))
        object.__setattr__(self, "to_id", _as_optional_str(self.to_id))
        _require_non_empty_string(self.event_id, "event_id")
        _require_non_empty_string(self.event_type, "event_type")
        _require_non_empty_string(self.topic, "topic")
        _require_non_empty_string(self.actor, "actor")
        _require_non_empty_string(self.timestamp, "timestamp")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "topic": self.topic,
            "artifact_ref": self.artifact_ref.to_dict(),
            "actor": self.actor,
            "timestamp": self.timestamp,
            "from_id": self.from_id,
            "to_id": self.to_id,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProvenanceEvent":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "event_id",
                "event_type",
                "topic",
                "artifact_ref",
                "actor",
                "timestamp",
                "from_id",
                "to_id",
                "metadata",
            },
            "provenance event",
        )
        return cls(
            schema_version=data.get("schema_version", SCHEMA_VERSION),
            event_id=_as_str(data.get("event_id")),
            event_type=_as_str(data.get("event_type")),
            topic=_as_str(data.get("topic")),
            artifact_ref=ArtifactRef.from_dict(_as_dict(data.get("artifact_ref"))),
            actor=_as_str(data.get("actor")),
            timestamp=_as_str(data.get("timestamp")),
            from_id=_as_optional_str(data.get("from_id")),
            to_id=_as_optional_str(data.get("to_id")),
            metadata=_as_dict(data.get("metadata"), default={}),
        )


def _as_artifact_ref(value: ArtifactRef | dict[str, Any]) -> ArtifactRef:
    if isinstance(value, ArtifactRef):
        return value
    if isinstance(value, dict):
        return ArtifactRef.from_dict(value)
    raise TypeError("artifact_ref must be an ArtifactRef")
