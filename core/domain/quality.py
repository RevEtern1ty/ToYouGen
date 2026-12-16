"""Describe script validation results and checks against source evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from core.domain.artifacts.revision import ArtifactRef
from core.domain.editorial import EditorialRubric
from exceptions.validation import ValidationError


QUALITY_SCHEMA_VERSION = 1
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class ValidationReport:
    report_id: str
    topic_id: str
    artifact_ref: ArtifactRef
    revision_id: str
    content_sha256: str
    validator_version: str
    created_at: str
    status: str
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    schema_version: int = QUALITY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _validate_common_report(self)
        if self.status not in {"passed", "failed"}:
            raise ValidationError(
                "validation report status must be passed or failed"
            )

    def to_dict(self) -> dict[str, Any]:
        return _report_to_dict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ValidationReport":
        return cls(**_report_from_dict(data))


@dataclass(frozen=True)
class ArtifactFactCheckReport:
    report_id: str
    topic_id: str
    artifact_ref: ArtifactRef
    revision_id: str
    content_sha256: str
    validator_version: str
    created_at: str
    status: str
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)
    schema_version: int = QUALITY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _validate_common_report(self)
        if self.status not in {
            "passed",
            "requires_review",
            "warning",
            "failed",
        }:
            raise ValidationError(
                "fact-check report status is invalid"
            )
        if not isinstance(self.details, dict):
            raise ValidationError(
                "fact-check report details must be an object"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            **_report_to_dict(self),
            "details": dict(self.details),
        }

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
    ) -> "ArtifactFactCheckReport":
        values = _report_from_dict(data, allow_details=True)
        values["details"] = _mapping(data, "details")
        return cls(**values)


@dataclass(frozen=True)
class ContentQualityReport:
    report_id: str
    topic_id: str
    artifact_ref: ArtifactRef
    revision_id: str
    content_sha256: str
    validator_version: str
    created_at: str
    status: str
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    recommendations: tuple[str, ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    unresolved_claims: tuple[dict[str, Any], ...] = ()
    editorial_rubric: dict[str, Any] = field(default_factory=dict)
    source_anchors: tuple[dict[str, Any], ...] = ()
    schema_version: int = QUALITY_SCHEMA_VERSION

    @property
    def errors(self) -> tuple[str, ...]:
        return self.blockers

    def __post_init__(self) -> None:
        _validate_common_report(self)
        if self.status not in {"passed", "warning", "blocked"}:
            raise ValidationError("content quality report status is invalid")
        if not all(isinstance(item, str) for item in self.recommendations):
            raise ValidationError(
                "content quality recommendations must contain strings"
            )
        if not all(isinstance(item, dict) for item in self.evidence):
            raise ValidationError("content quality evidence must contain objects")
        if not all(isinstance(item, dict) for item in self.unresolved_claims):
            raise ValidationError(
                "content quality unresolved_claims must contain objects"
            )
        if not isinstance(self.editorial_rubric, dict):
            raise ValidationError("editorial_rubric must be an object")
        if self.editorial_rubric:
            EditorialRubric.from_dict(self.editorial_rubric)
        if not all(isinstance(item, dict) for item in self.source_anchors):
            raise ValidationError("source_anchors must contain objects")

    def to_dict(self) -> dict[str, Any]:
        return {
            **_report_to_dict(self),
            "blockers": list(self.blockers),
            "recommendations": list(self.recommendations),
            "evidence": [dict(item) for item in self.evidence],
            "unresolved_claims": [
                dict(item) for item in self.unresolved_claims
            ],
            "editorial_rubric": dict(self.editorial_rubric),
            "source_anchors": [dict(item) for item in self.source_anchors],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContentQualityReport":
        extra_fields = {
            "blockers",
            "recommendations",
            "evidence",
            "unresolved_claims",
            "editorial_rubric",
            "source_anchors",
        }
        common = {
            key: value for key, value in data.items() if key not in extra_fields
        }
        values = _report_from_dict(common)
        blockers = _string_tuple(data, "blockers")
        if values["errors"] != blockers:
            raise ValidationError("content quality blockers must match errors")
        values.pop("errors")
        values["blockers"] = blockers
        values["recommendations"] = _string_tuple(data, "recommendations")
        values["evidence"] = _mapping_tuple(data, "evidence")
        values["unresolved_claims"] = _mapping_tuple(
            data,
            "unresolved_claims",
        )
        values["editorial_rubric"] = (
            _mapping(data, "editorial_rubric")
            if "editorial_rubric" in data
            else {}
        )
        values["source_anchors"] = (
            _mapping_tuple(data, "source_anchors")
            if "source_anchors" in data
            else ()
        )
        return cls(**values)


def _validate_common_report(report: Any) -> None:
    if report.schema_version != QUALITY_SCHEMA_VERSION:
        raise ValidationError("unsupported quality report schema version")
    for value, label in (
        (report.report_id, "report_id"),
        (report.topic_id, "topic_id"),
        (report.revision_id, "revision_id"),
        (report.validator_version, "validator_version"),
        (report.created_at, "created_at"),
    ):
        if not isinstance(value, str) or not value:
            raise ValidationError(f"{label} must be a non-empty string")
    if not _SAFE_ID_RE.fullmatch(report.report_id):
        raise ValidationError("report_id is not storage-safe")
    if not _SAFE_ID_RE.fullmatch(report.revision_id):
        raise ValidationError("revision_id is not storage-safe")
    if not _SHA256_RE.fullmatch(report.content_sha256):
        raise ValidationError("content_sha256 must be lowercase SHA-256")
    if not isinstance(report.artifact_ref, ArtifactRef):
        raise ValidationError("artifact_ref must be an ArtifactRef")
    if not all(isinstance(item, str) for item in report.errors):
        raise ValidationError("errors must contain strings")
    if not all(isinstance(item, str) for item in report.warnings):
        raise ValidationError("warnings must contain strings")
    if not isinstance(report.metrics, dict):
        raise ValidationError("metrics must be an object")


def _report_to_dict(report: Any) -> dict[str, Any]:
    return {
        "schema_version": report.schema_version,
        "report_id": report.report_id,
        "topic_id": report.topic_id,
        "artifact_ref": report.artifact_ref.to_dict(),
        "artifact_kind": report.artifact_ref.kind.value,
        "artifact_id": report.artifact_ref.artifact_id,
        "revision_id": report.revision_id,
        "content_sha256": report.content_sha256,
        "validator_version": report.validator_version,
        "created_at": report.created_at,
        "status": report.status,
        "errors": list(report.errors),
        "warnings": list(report.warnings),
        "metrics": dict(report.metrics),
    }


def _report_from_dict(
    data: dict[str, Any],
    *,
    allow_details: bool = False,
) -> dict[str, Any]:
    allowed = {
        "schema_version",
        "report_id",
        "topic_id",
        "artifact_ref",
        "artifact_kind",
        "artifact_id",
        "revision_id",
        "content_sha256",
        "validator_version",
        "created_at",
        "status",
        "errors",
        "warnings",
        "metrics",
    }
    if allow_details:
        allowed.add("details")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown quality report fields: {', '.join(unknown)}"
        )
    artifact_data = data.get("artifact_ref")
    if not isinstance(artifact_data, dict):
        raise ValidationError("artifact_ref must be an object")
    artifact_ref = ArtifactRef.from_dict(artifact_data)
    if data.get("artifact_kind") != artifact_ref.kind.value:
        raise ValidationError("artifact_kind does not match artifact_ref")
    if data.get("artifact_id") != artifact_ref.artifact_id:
        raise ValidationError("artifact_id does not match artifact_ref")
    return {
        "schema_version": _integer(data, "schema_version"),
        "report_id": _string(data, "report_id"),
        "topic_id": _string(data, "topic_id"),
        "artifact_ref": artifact_ref,
        "revision_id": _string(data, "revision_id"),
        "content_sha256": _string(data, "content_sha256"),
        "validator_version": _string(data, "validator_version"),
        "created_at": _string(data, "created_at"),
        "status": _string(data, "status"),
        "errors": _string_tuple(data, "errors"),
        "warnings": _string_tuple(data, "warnings"),
        "metrics": _mapping(data, "metrics"),
    }


def _string(data: dict[str, Any], field_name: str) -> str:
    value = data.get(field_name)
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _integer(data: dict[str, Any], field_name: str) -> int:
    value = data.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be an integer")
    return value


def _mapping(data: dict[str, Any], field_name: str) -> dict[str, Any]:
    value = data.get(field_name)
    if not isinstance(value, dict):
        raise ValidationError(f"{field_name} must be an object")
    return dict(value)


def _string_tuple(
    data: dict[str, Any],
    field_name: str,
) -> tuple[str, ...]:
    value = data.get(field_name)
    if not isinstance(value, list) or not all(
        isinstance(item, str) for item in value
    ):
        raise ValidationError(f"{field_name} must be a list of strings")
    return tuple(value)


def _mapping_tuple(
    data: dict[str, Any],
    field_name: str,
) -> tuple[dict[str, Any], ...]:
    value = data.get(field_name)
    if not isinstance(value, list) or not all(
        isinstance(item, dict) for item in value
    ):
        raise ValidationError(f"{field_name} must be a list of objects")
    return tuple(dict(item) for item in value)
