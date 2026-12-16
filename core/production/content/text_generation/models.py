"""Define the structured documents exchanged between text generation stages."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from core.domain.story import StoryBeat, StoryPlan


@dataclass
class OutlineSection:
    id: str
    title: str
    purpose: str
    key_points: list[str] = field(default_factory=list)
    estimated_duration_sec: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OutlineSection":
        _reject_unknown_fields(
            data,
            {
                "id",
                "title",
                "purpose",
                "key_points",
                "estimated_duration_sec",
            },
            "outline section",
        )
        return cls(
            id=_as_str(data.get("id")),
            title=_as_str(data.get("title")),
            purpose=_as_str(data.get("purpose")),
            key_points=_as_str_list(data.get("key_points")),
            estimated_duration_sec=_as_int(data.get("estimated_duration_sec")),
        )


@dataclass
class OutlineDocument:
    topic: str
    title: str
    language: str
    target_duration_sec: int
    style: str
    sections: list[OutlineSection] = field(default_factory=list)
    story_plan: StoryPlan | None = None

    def to_dict(self) -> dict:
        value = asdict(self)
        value["story_plan"] = (
            self.story_plan.to_dict() if self.story_plan is not None else None
        )
        return value

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OutlineDocument":
        _reject_unknown_fields(
            data,
            {
                "topic",
                "title",
                "language",
                "target_duration_sec",
                "style",
                "sections",
                "story_plan",
            },
            "outline",
        )
        return cls(
            topic=_as_str(data.get("topic")),
            title=_as_str(data.get("title")),
            language=_as_str(data.get("language")),
            target_duration_sec=_as_int(data.get("target_duration_sec")),
            style=_as_str(data.get("style")),
            sections=[
                OutlineSection.from_dict(section)
                for section in _as_dict_list(data.get("sections"))
            ],
            story_plan=(
                StoryPlan.from_dict(data["story_plan"])
                if data.get("story_plan") is not None
                else None
            ),
        )


@dataclass
class ScenePlan:
    id: str
    section_id: str
    order: int
    title: str
    narration_goal: str
    narration: str
    duration_sec_estimate: int
    visual_summary: str
    mood: str
    image_count: int
    fact_claim_ids: list[str] = field(default_factory=list)
    status: str = "planned"
    beats: list[StoryBeat] = field(default_factory=list)

    def to_dict(self) -> dict:
        value = asdict(self)
        value["beats"] = [beat.to_dict() for beat in self.beats]
        return value

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScenePlan":
        _reject_unknown_fields(
            data,
            {
                "id",
                "section_id",
                "order",
                "title",
                "narration_goal",
                "narration",
                "duration_sec_estimate",
                "visual_summary",
                "mood",
                "image_count",
                "fact_claim_ids",
                "status",
                "beats",
            },
            "scene plan",
        )
        return cls(
            id=_as_str(data.get("id")),
            section_id=_as_str(data.get("section_id")),
            order=_as_int(data.get("order")),
            title=_as_str(data.get("title")),
            narration_goal=_as_str(data.get("narration_goal")),
            narration=_as_str(data.get("narration")),
            duration_sec_estimate=_as_int(data.get("duration_sec_estimate")),
            visual_summary=_as_str(data.get("visual_summary")),
            mood=_as_str(data.get("mood")),
            image_count=_as_int(data.get("image_count")),
            fact_claim_ids=_as_str_list(data.get("fact_claim_ids")),
            status=_as_str(data.get("status")) or "planned",
            beats=[
                StoryBeat.from_dict(beat)
                for beat in _as_dict_list(data.get("beats"))
            ],
        )


@dataclass
class ScenesDocument:
    topic: str
    scenes: list[ScenePlan] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScenesDocument":
        _reject_unknown_fields(data, {"topic", "scenes"}, "scenes document")
        return cls(
            topic=_as_str(data.get("topic")),
            scenes=[
                ScenePlan.from_dict(scene)
                for scene in _as_dict_list(data.get("scenes"))
            ],
        )


@dataclass
class SceneScript:
    id: str
    title: str
    narration: str
    word_count: int
    estimated_duration_sec: int
    status: str

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneScript":
        _reject_unknown_fields(
            data,
            {
                "id",
                "title",
                "narration",
                "word_count",
                "estimated_duration_sec",
                "status",
            },
            "scene script",
        )
        return cls(
            id=_as_str(data.get("id")),
            title=_as_str(data.get("title")),
            narration=_as_str(data.get("narration")),
            word_count=_as_int(data.get("word_count")),
            estimated_duration_sec=_as_int(data.get("estimated_duration_sec")),
            status=_as_str(data.get("status")),
        )


@dataclass
class SceneScriptsDocument:
    topic: str
    scenes: list[SceneScript] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SceneScriptsDocument":
        _reject_unknown_fields(
            data,
            {"topic", "scenes"},
            "scene scripts document",
        )
        return cls(
            topic=_as_str(data.get("topic")),
            scenes=[
                SceneScript.from_dict(scene)
                for scene in _as_dict_list(data.get("scenes"))
            ],
        )


def _as_str(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("expected string")
    return value


def _as_int(value: Any) -> int:
    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("expected integer")
    return value


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise TypeError("expected list")
    if not all(isinstance(item, str) for item in value):
        raise TypeError("expected list of strings")
    return value


def _as_dict_list(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise TypeError("expected list")
    if not all(isinstance(item, dict) for item in value):
        raise TypeError("expected list of objects")
    return value


def _reject_unknown_fields(
    data: dict[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"unknown {label} fields: {', '.join(unknown)}")
