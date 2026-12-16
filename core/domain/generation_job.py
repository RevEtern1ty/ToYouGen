"""Define generation job states, errors and persisted progress."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any

from core.domain.artifacts.revision import ArtifactRef
from exceptions.validation import ValidationError


JOB_SCHEMA_VERSION = 1
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class GenerationJobStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED = "CANCELLED"


TERMINAL_JOB_STATUSES = {
    GenerationJobStatus.SUCCEEDED,
    GenerationJobStatus.FAILED,
    GenerationJobStatus.CANCELLED,
}


@dataclass(frozen=True)
class GenerationJobError:
    error_type: str
    message: str
    retryable: bool

    def __post_init__(self) -> None:
        if not self.error_type or not isinstance(self.error_type, str):
            raise ValidationError("job error_type must be non-empty")
        if not isinstance(self.message, str) or not self.message:
            raise ValidationError("job error message must be non-empty")
        if not isinstance(self.retryable, bool):
            raise ValidationError("job error retryable must be boolean")

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_type": self.error_type,
            "message": self.message,
            "retryable": self.retryable,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GenerationJobError":
        return cls(
            error_type=_string(data, "error_type"),
            message=_string(data, "message"),
            retryable=_boolean(data, "retryable"),
        )


@dataclass(frozen=True)
class GenerationJob:
    job_id: str
    topic_id: str
    operation: str
    target_artifact: ArtifactRef
    target_scene: str | None
    requested_at: str
    started_at: str | None
    completed_at: str | None
    status: GenerationJobStatus
    progress: int
    current_stage: str
    retry_count: int
    cancellation_requested: bool
    error: GenerationJobError | None
    result_revision_ids: tuple[str, ...]
    log_reference: str
    version: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = JOB_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "status",
            GenerationJobStatus(self.status),
        )
        if self.schema_version != JOB_SCHEMA_VERSION:
            raise ValidationError("unsupported generation job schema")
        for value, label in (
            (self.job_id, "job_id"),
            (self.topic_id, "topic_id"),
            (self.operation, "operation"),
            (self.requested_at, "requested_at"),
            (self.current_stage, "current_stage"),
            (self.log_reference, "log_reference"),
        ):
            if not isinstance(value, str) or not value:
                raise ValidationError(f"{label} must be non-empty")
        if not _SAFE_ID_RE.fullmatch(self.job_id):
            raise ValidationError("job_id is not storage-safe")
        if self.target_scene is not None and (
            not isinstance(self.target_scene, str)
            or not _SAFE_ID_RE.fullmatch(self.target_scene)
        ):
            raise ValidationError("target_scene is not storage-safe")
        if not 0 <= self.progress <= 100:
            raise ValidationError("job progress must be between 0 and 100")
        if self.retry_count < 0:
            raise ValidationError("retry_count must be non-negative")
        if self.version <= 0:
            raise ValidationError("job version must be positive")
        if not isinstance(self.cancellation_requested, bool):
            raise ValidationError(
                "cancellation_requested must be boolean"
            )
        if not isinstance(self.metadata, dict):
            raise ValidationError("job metadata must be an object")
        for revision_id in self.result_revision_ids:
            if not isinstance(revision_id, str) or not _SAFE_ID_RE.fullmatch(
                revision_id
            ):
                raise ValidationError(
                    "result revision id is not storage-safe"
                )

    def evolve(self, **changes: Any) -> "GenerationJob":
        return replace(self, version=self.version + 1, **changes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "job_id": self.job_id,
            "topic_id": self.topic_id,
            "operation": self.operation,
            "target_artifact": self.target_artifact.to_dict(),
            "target_scene": self.target_scene,
            "requested_at": self.requested_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "status": self.status.value,
            "progress": self.progress,
            "current_stage": self.current_stage,
            "retry_count": self.retry_count,
            "cancellation_requested": self.cancellation_requested,
            "error": (
                self.error.to_dict() if self.error is not None else None
            ),
            "result_revision_ids": list(self.result_revision_ids),
            "log_reference": self.log_reference,
            "version": self.version,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GenerationJob":
        error = data.get("error")
        target = data.get("target_artifact")
        if not isinstance(target, dict):
            raise ValidationError("target_artifact must be an object")
        revisions = data.get("result_revision_ids")
        if not isinstance(revisions, list) or not all(
            isinstance(item, str) for item in revisions
        ):
            raise ValidationError(
                "result_revision_ids must be a list of strings"
            )
        metadata = data.get("metadata")
        if not isinstance(metadata, dict):
            raise ValidationError("job metadata must be an object")
        return cls(
            schema_version=_integer(data, "schema_version"),
            job_id=_string(data, "job_id"),
            topic_id=_string(data, "topic_id"),
            operation=_string(data, "operation"),
            target_artifact=ArtifactRef.from_dict(target),
            target_scene=_optional_string(data, "target_scene"),
            requested_at=_string(data, "requested_at"),
            started_at=_optional_string(data, "started_at"),
            completed_at=_optional_string(data, "completed_at"),
            status=GenerationJobStatus(_string(data, "status")),
            progress=_integer(data, "progress"),
            current_stage=_string(data, "current_stage"),
            retry_count=_integer(data, "retry_count"),
            cancellation_requested=_boolean(
                data,
                "cancellation_requested",
            ),
            error=(
                GenerationJobError.from_dict(error)
                if isinstance(error, dict)
                else None
            ),
            result_revision_ids=tuple(revisions),
            log_reference=_string(data, "log_reference"),
            version=_integer(data, "version"),
            metadata=dict(metadata),
        )


def _string(data: dict[str, Any], field_name: str) -> str:
    value = data.get(field_name)
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _optional_string(
    data: dict[str, Any],
    field_name: str,
) -> str | None:
    value = data.get(field_name)
    if value is not None and not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string or null")
    return value


def _integer(data: dict[str, Any], field_name: str) -> int:
    value = data.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be an integer")
    return value


def _boolean(data: dict[str, Any], field_name: str) -> bool:
    value = data.get(field_name)
    if not isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a boolean")
    return value
