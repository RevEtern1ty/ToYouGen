"""Represent timed visual events for a scene or production."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from core.domain.story import VISUAL_INTENTS
from exceptions.validation import ValidationError


VISUAL_EVENT_SCHEMA_VERSION = 1
VISUAL_EVENT_PLAN_VERSION = "visual-event-plan/1"
VISUAL_TYPES = frozenset(
    {
        "diagram",
        "source_excerpt",
        "archival_or_photographic_texture",
        "map",
        "timeline",
        "macro_detail",
        "kinetic_text_emphasis",
        "chart",
        "ui_demo_capture",
        "branded_card",
        "scene_specific_motif",
    }
)
VISUAL_MOTION_MODES = frozenset(
    {"static", "subtle_motion", "native_motion", "kinetic"}
)
VISUAL_REVIEW_STATES = frozenset({"clear", "conflict", "review"})
CROP_COMPATIBILITY_STATES = frozenset(
    {"compatible", "incompatible", "review"}
)
VISUAL_PLAN_SUMMARIES = frozenset(
    {"BLOCKED", "WARNINGS", "REVIEW_REQUIRED"}
)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


@dataclass(frozen=True)
class VisualEvent:
    event_id: str
    beat_id: str
    scene_id: str
    intent: str
    visual_type: str
    start_sec: float
    end_sec: float
    duration_sec: float
    description: str
    event_purpose: str
    motion_mode: str
    source_ids: tuple[str, ...] = ()
    asset_revision_id: str | None = None
    explicit_hold_reason: str | None = None
    subtitle_safe_area: str = "review"
    crop_compatibility: str = "review"
    schema_version: int = VISUAL_EVENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_EVENT_SCHEMA_VERSION:
            raise ValidationError("unsupported visual event schema_version")
        for value, name in (
            (self.event_id, "event_id"),
            (self.beat_id, "beat_id"),
            (self.scene_id, "scene_id"),
        ):
            _safe_id(value, name)
        if self.intent not in VISUAL_INTENTS:
            raise ValidationError("visual event intent is invalid")
        if self.visual_type not in VISUAL_TYPES:
            raise ValidationError("visual event type is invalid")
        _bounded_number(self.start_sec, "start_sec", 0.0, 86400.0)
        _bounded_number(self.end_sec, "end_sec", 0.001, 86400.0)
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        if self.end_sec <= self.start_sec:
            raise ValidationError("visual event end_sec must follow start_sec")
        if not math.isclose(
            self.duration_sec,
            self.end_sec - self.start_sec,
            abs_tol=0.001,
        ):
            raise ValidationError("visual event duration does not match its range")
        _required_text(self.description, "description")
        _required_text(self.event_purpose, "event_purpose")
        if self.motion_mode not in VISUAL_MOTION_MODES:
            raise ValidationError("visual event motion_mode is invalid")
        if not isinstance(self.source_ids, tuple):
            raise ValidationError("visual event source_ids must be a tuple")
        for source_id in self.source_ids:
            _safe_id(source_id, "source_id")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValidationError("visual event source_ids must be unique")
        if self.asset_revision_id is not None:
            _safe_id(self.asset_revision_id, "asset_revision_id")
        if self.explicit_hold_reason is not None:
            _required_text(self.explicit_hold_reason, "explicit_hold_reason")
        if self.subtitle_safe_area not in VISUAL_REVIEW_STATES:
            raise ValidationError("subtitle_safe_area is invalid")
        if self.crop_compatibility not in CROP_COMPATIBILITY_STATES:
            raise ValidationError("crop_compatibility is invalid")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "source_ids": list(self.source_ids)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VisualEvent":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "visual event",
        )
        source_ids = data.get("source_ids", [])
        if not isinstance(source_ids, list):
            raise ValidationError("visual event source_ids must be a list")
        data["source_ids"] = tuple(source_ids)
        return cls(**data)


@dataclass(frozen=True)
class VisualEventPlan:
    topic: str
    final_script_revision_id: str
    scene_plan_revision_id: str
    events: tuple[VisualEvent, ...]
    metrics: dict[str, Any]
    blockers: tuple[str, ...]
    warnings: tuple[str, ...]
    automated_summary: str
    human_review_required: bool
    limitations: tuple[str, ...]
    plan_version: str = VISUAL_EVENT_PLAN_VERSION
    schema_version: int = VISUAL_EVENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_EVENT_SCHEMA_VERSION:
            raise ValidationError("unsupported visual event plan schema_version")
        if self.plan_version != VISUAL_EVENT_PLAN_VERSION:
            raise ValidationError("unsupported visual event plan_version")
        for value, name in (
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.scene_plan_revision_id, "scene_plan_revision_id"),
        ):
            _safe_id(value, name)
        if not isinstance(self.events, tuple) or not self.events:
            raise ValidationError("visual event plan must contain events")
        event_ids = tuple(item.event_id for item in self.events)
        if len(set(event_ids)) != len(event_ids):
            raise ValidationError("visual event IDs must be unique")
        for previous, current in zip(self.events, self.events[1:]):
            if current.start_sec < previous.end_sec - 0.001:
                raise ValidationError("visual events must not overlap")
        if not isinstance(self.metrics, dict):
            raise ValidationError("visual event metrics must be an object")
        _text_tuple(self.blockers, "blockers", allow_empty=True)
        _text_tuple(self.warnings, "warnings", allow_empty=True)
        if self.automated_summary not in VISUAL_PLAN_SUMMARIES:
            raise ValidationError("visual event automated_summary is invalid")
        expected_summary = (
            "BLOCKED"
            if self.blockers
            else "WARNINGS"
            if self.warnings
            else "REVIEW_REQUIRED"
        )
        if self.automated_summary != expected_summary:
            raise ValidationError("visual event automated_summary is inconsistent")
        if self.human_review_required is not True:
            raise ValidationError("visual event plan must require human review")
        _text_tuple(self.limitations, "limitations")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "plan_version": self.plan_version,
            "topic": self.topic,
            "final_script_revision_id": self.final_script_revision_id,
            "scene_plan_revision_id": self.scene_plan_revision_id,
            "events": [item.to_dict() for item in self.events],
            "metrics": dict(self.metrics),
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
            "automated_summary": self.automated_summary,
            "human_review_required": self.human_review_required,
            "limitations": list(self.limitations),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VisualEventPlan":
        data = _strict_mapping(
            value,
            set(cls.__dataclass_fields__),
            "visual event plan",
        )
        events = data.get("events")
        if not isinstance(events, list):
            raise ValidationError("visual event plan events must be a list")
        data["events"] = tuple(VisualEvent.from_dict(item) for item in events)
        for field_name in ("blockers", "warnings", "limitations"):
            items = data.get(field_name)
            if not isinstance(items, list):
                raise ValidationError(f"{field_name} must be a list")
            data[field_name] = tuple(items)
        metrics = data.get("metrics")
        if not isinstance(metrics, Mapping):
            raise ValidationError("visual event metrics must be an object")
        data["metrics"] = dict(metrics)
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


def _bounded_number(
    value: Any,
    name: str,
    minimum: float,
    maximum: float,
) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number")
    if not math.isfinite(float(value)) or not minimum <= float(value) <= maximum:
        raise ValidationError(f"{name} is outside the allowed range")


def _text_tuple(value: Any, name: str, *, allow_empty: bool = False) -> None:
    if not isinstance(value, tuple) or (not allow_empty and not value):
        raise ValidationError(f"{name} must be a tuple of strings")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ValidationError(f"{name} must be a tuple of strings")
