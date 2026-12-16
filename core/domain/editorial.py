"""Represent editorial criteria and reviews of generated content."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Mapping

from exceptions.validation import ValidationError


EDITORIAL_RUBRIC_SCHEMA_VERSION = 1
EDITORIAL_RUBRIC_VERSION = "editorial-rubric/1"
EDITORIAL_DIMENSIONS = (
    "hook_clarity",
    "promise_clarity",
    "causal_progression",
    "scene_necessity",
    "evidence_integration",
    "transition_quality",
    "repetition",
    "cognitive_load",
    "visualizability",
    "pacing",
    "payoff",
    "conclusion",
    "language_quality",
    "source_coverage",
)
EDITORIAL_DIMENSION_STATUSES = frozenset(
    {"PASS", "WARNING", "BLOCKER", "REVIEW"}
)
EDITORIAL_ASSESSMENT_SCOPES = frozenset(
    {"objective_indicator", "human_judgment"}
)
EDITORIAL_REVIEW_DECISIONS = frozenset(
    {"APPROVED", "REVISIONS_REQUIRED"}
)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@+-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class EditorialDimension:
    dimension_id: str
    status: str
    assessment_scope: str
    measured_evidence: dict[str, Any]
    explanation: str
    remediation: str

    def __post_init__(self) -> None:
        if self.dimension_id not in EDITORIAL_DIMENSIONS:
            raise ValidationError("editorial dimension_id is invalid")
        if self.status not in EDITORIAL_DIMENSION_STATUSES:
            raise ValidationError("editorial dimension status is invalid")
        if self.assessment_scope not in EDITORIAL_ASSESSMENT_SCOPES:
            raise ValidationError("editorial assessment_scope is invalid")
        if not isinstance(self.measured_evidence, dict):
            raise ValidationError("measured_evidence must be an object")
        _required_text(self.explanation, "explanation")
        _required_text(self.remediation, "remediation")
        if self.assessment_scope == "human_judgment" and self.status == "PASS":
            raise ValidationError(
                "human-judgment dimensions cannot be automatically passed"
            )

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "measured_evidence": dict(self.measured_evidence)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "EditorialDimension":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "editorial dimension",
        )
        evidence = data.get("measured_evidence")
        if not isinstance(evidence, Mapping):
            raise ValidationError("measured_evidence must be an object")
        data["measured_evidence"] = dict(evidence)
        return cls(**data)


@dataclass(frozen=True)
class EditorialRubric:
    dimensions: tuple[EditorialDimension, ...]
    automated_summary: str
    human_review_required: bool
    limitations: tuple[str, ...]
    rubric_version: str = EDITORIAL_RUBRIC_VERSION
    schema_version: int = EDITORIAL_RUBRIC_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != EDITORIAL_RUBRIC_SCHEMA_VERSION:
            raise ValidationError("unsupported editorial rubric schema_version")
        if self.rubric_version != EDITORIAL_RUBRIC_VERSION:
            raise ValidationError("unsupported editorial rubric_version")
        if not isinstance(self.dimensions, tuple):
            raise ValidationError("editorial dimensions must be a tuple")
        identifiers = tuple(item.dimension_id for item in self.dimensions)
        if identifiers != EDITORIAL_DIMENSIONS:
            raise ValidationError(
                "editorial rubric must contain every dimension in contract order"
            )
        if self.automated_summary not in {
            "BLOCKED",
            "WARNINGS",
            "REVIEW_REQUIRED",
        }:
            raise ValidationError("editorial automated_summary is invalid")
        if self.human_review_required is not True:
            raise ValidationError("editorial rubric must require human review")
        _text_tuple(self.limitations, "limitations")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "rubric_version": self.rubric_version,
            "automated_summary": self.automated_summary,
            "human_review_required": self.human_review_required,
            "limitations": list(self.limitations),
            "dimensions": [item.to_dict() for item in self.dimensions],
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "EditorialRubric":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "editorial rubric",
        )
        dimensions = data.get("dimensions")
        if not isinstance(dimensions, list):
            raise ValidationError("editorial dimensions must be a list")
        data["dimensions"] = tuple(
            EditorialDimension.from_dict(item) for item in dimensions
        )
        limitations = data.get("limitations")
        if not isinstance(limitations, list):
            raise ValidationError("limitations must be a list")
        data["limitations"] = tuple(limitations)
        return cls(**data)


@dataclass(frozen=True)
class EditorialChecklistItem:
    dimension_id: str
    acknowledged: bool
    note: str

    def __post_init__(self) -> None:
        if self.dimension_id not in EDITORIAL_DIMENSIONS:
            raise ValidationError("editorial checklist dimension_id is invalid")
        if self.acknowledged is not True:
            raise ValidationError("every editorial dimension must be acknowledged")
        _required_text(self.note, "editorial checklist note")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "EditorialChecklistItem":
        return cls(
            **_strict_mapping(
                value,
                set(cls.__dataclass_fields__),
                "editorial checklist item",
            )
        )


@dataclass(frozen=True)
class EditorialReview:
    review_id: str
    topic_id: str
    revision_id: str
    content_sha256: str
    operator_id: str
    decision: str
    notes: str
    created_at: str
    checklist: tuple[EditorialChecklistItem, ...]
    rubric_version: str = EDITORIAL_RUBRIC_VERSION
    schema_version: int = EDITORIAL_RUBRIC_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != EDITORIAL_RUBRIC_SCHEMA_VERSION:
            raise ValidationError("unsupported editorial review schema_version")
        if self.rubric_version != EDITORIAL_RUBRIC_VERSION:
            raise ValidationError("unsupported editorial review rubric_version")
        for value, name in (
            (self.review_id, "review_id"),
            (self.topic_id, "topic_id"),
            (self.revision_id, "revision_id"),
            (self.operator_id, "operator_id"),
        ):
            _safe_id(value, name)
        if not _SHA256_RE.fullmatch(self.content_sha256):
            raise ValidationError("content_sha256 must be lowercase SHA-256")
        if self.decision not in EDITORIAL_REVIEW_DECISIONS:
            raise ValidationError("editorial review decision is invalid")
        _required_text(self.notes, "editorial review notes")
        try:
            datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValidationError("created_at must be an ISO-8601 timestamp") from exc
        if not isinstance(self.checklist, tuple):
            raise ValidationError("editorial checklist must be a tuple")
        identifiers = tuple(item.dimension_id for item in self.checklist)
        if identifiers != EDITORIAL_DIMENSIONS:
            raise ValidationError(
                "editorial checklist must acknowledge every rubric dimension in order"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "checklist": [item.to_dict() for item in self.checklist],
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "EditorialReview":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "editorial review",
        )
        checklist = data.get("checklist")
        if not isinstance(checklist, list):
            raise ValidationError("editorial checklist must be a list")
        data["checklist"] = tuple(
            EditorialChecklistItem.from_dict(item) for item in checklist
        )
        return cls(**data)


def _strict_mapping(
    value: Mapping[str, Any],
    allowed: set[str],
    label: str,
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{label} must be an object")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )
    return dict(value)


def _required_text(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")


def _safe_id(value: Any, name: str) -> None:
    _required_text(value, name)
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValidationError(f"{name} must be storage-safe")


def _text_tuple(value: Any, name: str) -> None:
    if not isinstance(value, tuple) or not value:
        raise ValidationError(f"{name} must be a non-empty tuple")
    for item in value:
        _required_text(item, name)
