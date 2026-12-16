"""Represent story plans and the beats that organize an episode."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from exceptions.validation import ValidationError


STORY_SCHEMA_VERSION = 1
STORY_STRATEGY_VERSION = "story_strategy_v1"
STORY_BEAT_FUNCTIONS = frozenset(
    {
        "orient",
        "hook",
        "question",
        "claim",
        "evidence",
        "demonstration",
        "contradiction",
        "emotion",
        "reset_attention",
        "payoff",
        "conclusion",
    }
)
VISUAL_INTENTS = frozenset(
    {
        "EXPLAIN",
        "PROVE",
        "ORIENT",
        "EMOTION",
        "RESET_ATTENTION",
        "COMPARE",
        "TIMELINE",
        "SOURCE_CALLOUT",
        "DATA",
        "TRANSITION",
    }
)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


@dataclass(frozen=True)
class StoryPlan:
    audience: str
    core_promise: str
    opening_hook: str
    primary_question: str
    causal_spine: tuple[str, ...]
    tension_or_uncertainty: str
    evidence_progression: tuple[str, ...]
    curiosity_gaps: tuple[str, ...]
    re_hook_points: tuple[str, ...]
    mini_payoffs: tuple[str, ...]
    final_payoff: str
    practical_conclusion: str
    callback: str
    optional_cta: str | None = None
    strategy_preset: str = "documentary_v1"
    strategy_version: str = STORY_STRATEGY_VERSION
    schema_version: int = STORY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != STORY_SCHEMA_VERSION:
            raise ValidationError("unsupported story plan schema_version")
        _required_text(self.strategy_preset, "strategy_preset")
        if self.strategy_version != STORY_STRATEGY_VERSION:
            raise ValidationError("unsupported story strategy_version")
        for value, name in (
            (self.audience, "audience"),
            (self.core_promise, "core_promise"),
            (self.opening_hook, "opening_hook"),
            (self.primary_question, "primary_question"),
            (self.tension_or_uncertainty, "tension_or_uncertainty"),
            (self.final_payoff, "final_payoff"),
            (self.practical_conclusion, "practical_conclusion"),
            (self.callback, "callback"),
        ):
            _required_text(value, name)
        for values, name in (
            (self.causal_spine, "causal_spine"),
            (self.evidence_progression, "evidence_progression"),
            (self.curiosity_gaps, "curiosity_gaps"),
            (self.re_hook_points, "re_hook_points"),
            (self.mini_payoffs, "mini_payoffs"),
        ):
            _text_tuple(values, name)
        if len(self.causal_spine) < 2:
            raise ValidationError("causal_spine must contain at least two steps")
        if self.optional_cta is not None:
            _required_text(self.optional_cta, "optional_cta")

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        for name in (
            "causal_spine",
            "evidence_progression",
            "curiosity_gaps",
            "re_hook_points",
            "mini_payoffs",
        ):
            value[name] = list(value[name])
        return value

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "StoryPlan":
        data = _strict_mapping(value, _story_fields(), "story plan")
        for name in (
            "causal_spine",
            "evidence_progression",
            "curiosity_gaps",
            "re_hook_points",
            "mini_payoffs",
        ):
            data[name] = _string_tuple(data.get(name), name)
        return cls(**data)


@dataclass(frozen=True)
class StoryBeat:
    beat_id: str
    function: str
    summary: str
    script_range: str
    visual_intent: str
    expected_duration_sec: int
    evidence_requirement: str
    source_ids: tuple[str, ...] = ()
    re_hook: str | None = None
    payoff: str | None = None
    schema_version: int = STORY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != STORY_SCHEMA_VERSION:
            raise ValidationError("unsupported story beat schema_version")
        _safe_id(self.beat_id, "beat_id")
        if self.function not in STORY_BEAT_FUNCTIONS:
            raise ValidationError("story beat function is invalid")
        for value, name in (
            (self.summary, "summary"),
            (self.script_range, "script_range"),
            (self.evidence_requirement, "evidence_requirement"),
        ):
            _required_text(value, name)
        if self.visual_intent not in VISUAL_INTENTS:
            raise ValidationError("story beat visual_intent is invalid")
        if isinstance(self.expected_duration_sec, bool) or not isinstance(
            self.expected_duration_sec,
            int,
        ):
            raise ValidationError("expected_duration_sec must be an integer")
        if self.expected_duration_sec <= 0:
            raise ValidationError("expected_duration_sec must be positive")
        _text_tuple(self.source_ids, "source_ids", allow_empty=True, safe_ids=True)
        if self.re_hook is not None:
            _required_text(self.re_hook, "re_hook")
        if self.payoff is not None:
            _required_text(self.payoff, "payoff")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "source_ids": list(self.source_ids)}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "StoryBeat":
        data = _strict_mapping(value, _beat_fields(), "story beat")
        data["source_ids"] = _string_tuple(
            data.get("source_ids", ()),
            "source_ids",
            allow_empty=True,
        )
        return cls(**data)


def _story_fields() -> set[str]:
    return set(StoryPlan.__dataclass_fields__)


def _beat_fields() -> set[str]:
    return set(StoryBeat.__dataclass_fields__)


def _strict_mapping(
    value: Mapping[str, Any],
    allowed: set[str],
    label: str,
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{label} must be an object")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValueError(f"unknown {label} fields: {', '.join(unknown)}")
    return dict(value)


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value


def _safe_id(value: Any, name: str) -> str:
    _required_text(value, name)
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValidationError(f"{name} must be storage-safe")
    return value


def _string_tuple(
    value: Any,
    name: str,
    *,
    allow_empty: bool = False,
) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{name} must be a list of strings")
    result = tuple(value)
    _text_tuple(result, name, allow_empty=allow_empty)
    return result


def _text_tuple(
    value: Any,
    name: str,
    *,
    allow_empty: bool = False,
    safe_ids: bool = False,
) -> None:
    if not isinstance(value, tuple):
        raise ValidationError(f"{name} must be a tuple")
    if not allow_empty and not value:
        raise ValidationError(f"{name} must not be empty")
    for item in value:
        if safe_ids:
            _safe_id(item, name)
        else:
            _required_text(item, name)
    if len(set(value)) != len(value):
        raise ValidationError(f"{name} values must be unique")
