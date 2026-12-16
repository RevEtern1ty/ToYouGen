"""Describe candidate title and thumbnail pairs for editorial review."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Mapping

from exceptions.validation import ValidationError


THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION = 1
THUMBNAIL_HYPOTHESIS_VERSION = "thumbnail-hypotheses/1"
THUMBNAIL_ANGLES = frozenset(
    {"evidence_question", "causal_chain", "hook_payoff"}
)
PROMISE_REVIEW_DECISIONS = frozenset({"APPROVED", "REVISIONS_REQUIRED"})
PROMISE_REVIEW_CHECKS = (
    "promise_match",
    "evidence_boundary",
    "title_thumbnail_consistency",
    "misleading_risk",
)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.@+-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class TitleThumbnailHypothesis:
    hypothesis_id: str
    angle: str
    title: str
    thumbnail_text: str
    thumbnail_concept: str
    promise_alignment_basis: str
    evidence_boundary: str
    misleading_risk: str
    automated_signals: dict[str, Any]
    schema_version: int = THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION:
            raise ValidationError("unsupported thumbnail hypothesis schema_version")
        _safe_id(self.hypothesis_id, "hypothesis_id")
        if self.angle not in THUMBNAIL_ANGLES:
            raise ValidationError("thumbnail hypothesis angle is invalid")
        for value, name in (
            (self.title, "title"),
            (self.thumbnail_text, "thumbnail_text"),
            (self.thumbnail_concept, "thumbnail_concept"),
            (self.promise_alignment_basis, "promise_alignment_basis"),
            (self.evidence_boundary, "evidence_boundary"),
            (self.misleading_risk, "misleading_risk"),
        ):
            _required_text(value, name)
        if len(self.title) > 100:
            raise ValidationError("hypothesis title must contain at most 100 characters")
        if len(self.thumbnail_text.split()) > 5:
            raise ValidationError("thumbnail_text must contain at most five words")
        if not isinstance(self.automated_signals, dict):
            raise ValidationError("automated_signals must be an object")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "automated_signals": dict(self.automated_signals)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "TitleThumbnailHypothesis":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "title/thumbnail hypothesis",
        )
        signals = data.get("automated_signals")
        if not isinstance(signals, Mapping):
            raise ValidationError("automated_signals must be an object")
        data["automated_signals"] = dict(signals)
        return cls(**data)


@dataclass(frozen=True)
class ThumbnailHypothesisSet:
    topic: str
    final_script_revision_id: str
    outline_revision_id: str
    set_sha256: str
    hypotheses: tuple[TitleThumbnailHypothesis, ...]
    automated_summary: str
    warnings: tuple[str, ...]
    human_review_required: bool
    review_checklist: tuple[str, ...]
    limitations: tuple[str, ...]
    hypothesis_version: str = THUMBNAIL_HYPOTHESIS_VERSION
    schema_version: int = THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION:
            raise ValidationError("unsupported thumbnail hypothesis set schema_version")
        if self.hypothesis_version != THUMBNAIL_HYPOTHESIS_VERSION:
            raise ValidationError("unsupported thumbnail hypothesis_version")
        for value, name in (
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.outline_revision_id, "outline_revision_id"),
        ):
            _safe_id(value, name)
        _sha256(self.set_sha256, "set_sha256")
        if not isinstance(self.hypotheses, tuple) or not 2 <= len(self.hypotheses) <= 3:
            raise ValidationError("thumbnail hypothesis set must contain two or three items")
        identifiers = tuple(item.hypothesis_id for item in self.hypotheses)
        if len(set(identifiers)) != len(identifiers):
            raise ValidationError("thumbnail hypothesis IDs must be unique")
        if self.automated_summary not in {"WARNINGS", "REVIEW_REQUIRED"}:
            raise ValidationError("thumbnail hypothesis automated_summary is invalid")
        _text_tuple(self.warnings, "warnings", allow_empty=True)
        if self.human_review_required is not True:
            raise ValidationError("thumbnail hypotheses must require human review")
        if self.review_checklist != PROMISE_REVIEW_CHECKS:
            raise ValidationError("promise review checklist is invalid")
        _text_tuple(self.limitations, "limitations")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "hypothesis_version": self.hypothesis_version,
            "topic": self.topic,
            "final_script_revision_id": self.final_script_revision_id,
            "outline_revision_id": self.outline_revision_id,
            "set_sha256": self.set_sha256,
            "hypotheses": [item.to_dict() for item in self.hypotheses],
            "automated_summary": self.automated_summary,
            "warnings": list(self.warnings),
            "human_review_required": self.human_review_required,
            "review_checklist": list(self.review_checklist),
            "limitations": list(self.limitations),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ThumbnailHypothesisSet":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "thumbnail hypothesis set",
        )
        hypotheses = data.get("hypotheses")
        if not isinstance(hypotheses, list):
            raise ValidationError("hypotheses must be a list")
        data["hypotheses"] = tuple(
            TitleThumbnailHypothesis.from_dict(item) for item in hypotheses
        )
        for name in ("warnings", "review_checklist", "limitations"):
            items = data.get(name)
            if not isinstance(items, list):
                raise ValidationError(f"{name} must be a list")
            data[name] = tuple(items)
        return cls(**data)


@dataclass(frozen=True)
class PromiseReviewChecklistItem:
    check_id: str
    acknowledged: bool
    note: str

    def __post_init__(self) -> None:
        if self.check_id not in PROMISE_REVIEW_CHECKS:
            raise ValidationError("promise review check_id is invalid")
        if self.acknowledged is not True:
            raise ValidationError("every promise review check must be acknowledged")
        _required_text(self.note, "promise review checklist note")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PromiseReviewChecklistItem":
        return cls(
            **_strict_mapping(
                value,
                set(cls.__dataclass_fields__),
                "promise review checklist item",
            )
        )


@dataclass(frozen=True)
class ThumbnailPromiseReview:
    review_id: str
    topic: str
    final_script_revision_id: str
    outline_revision_id: str
    set_sha256: str
    selected_hypothesis_id: str
    operator_id: str
    decision: str
    notes: str
    created_at: str
    checklist: tuple[PromiseReviewChecklistItem, ...]
    hypothesis_version: str = THUMBNAIL_HYPOTHESIS_VERSION
    schema_version: int = THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != THUMBNAIL_HYPOTHESIS_SCHEMA_VERSION:
            raise ValidationError("unsupported thumbnail promise review schema_version")
        if self.hypothesis_version != THUMBNAIL_HYPOTHESIS_VERSION:
            raise ValidationError("unsupported thumbnail hypothesis_version")
        for value, name in (
            (self.review_id, "review_id"),
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.outline_revision_id, "outline_revision_id"),
            (self.selected_hypothesis_id, "selected_hypothesis_id"),
            (self.operator_id, "operator_id"),
        ):
            _safe_id(value, name)
        _sha256(self.set_sha256, "set_sha256")
        if self.decision not in PROMISE_REVIEW_DECISIONS:
            raise ValidationError("thumbnail promise review decision is invalid")
        _required_text(self.notes, "thumbnail promise review notes")
        try:
            datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValidationError("created_at must be an ISO-8601 timestamp") from exc
        if not isinstance(self.checklist, tuple):
            raise ValidationError("promise review checklist must be a tuple")
        if tuple(item.check_id for item in self.checklist) != PROMISE_REVIEW_CHECKS:
            raise ValidationError("promise review checklist must be complete and ordered")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "checklist": [item.to_dict() for item in self.checklist],
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ThumbnailPromiseReview":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "thumbnail promise review",
        )
        checklist = data.get("checklist")
        if not isinstance(checklist, list):
            raise ValidationError("promise review checklist must be a list")
        data["checklist"] = tuple(
            PromiseReviewChecklistItem.from_dict(item) for item in checklist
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
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")
    return dict(value)


def _required_text(value: Any, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")


def _safe_id(value: Any, name: str) -> None:
    _required_text(value, name)
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValidationError(f"{name} must be storage-safe")


def _sha256(value: Any, name: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValidationError(f"{name} must be lowercase SHA-256")


def _text_tuple(value: Any, name: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, tuple) or (not allow_empty and not value):
        raise ValidationError(f"{name} must be a tuple of strings")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ValidationError(f"{name} must be a tuple of strings")
