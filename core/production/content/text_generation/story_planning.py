"""Turn story beats into guidance for outline and scene generation."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any, Mapping


_BEAT_FUNCTION_SEQUENCE = (
    "hook",
    "question",
    "orient",
    "claim",
    "evidence",
    "demonstration",
    "contradiction",
    "emotion",
    "reset_attention",
    "evidence",
    "payoff",
    "conclusion",
)
_VISUAL_INTENT_BY_FUNCTION = {
    "orient": "ORIENT",
    "hook": "RESET_ATTENTION",
    "question": "EXPLAIN",
    "claim": "EXPLAIN",
    "evidence": "PROVE",
    "demonstration": "DATA",
    "contradiction": "COMPARE",
    "emotion": "EMOTION",
    "reset_attention": "RESET_ATTENTION",
    "payoff": "SOURCE_CALLOUT",
    "conclusion": "TRANSITION",
}


def upgrade_outline_story_plan(value: Mapping[str, Any]) -> dict[str, Any]:
    data = deepcopy(dict(value))
    if isinstance(data.get("story_plan"), Mapping):
        return data

    title = _text(data.get("title"), "the topic")
    style = _text(data.get("style"), "documentary")
    sections = [
        item
        for item in data.get("sections", [])
        if isinstance(item, Mapping)
    ]
    key_points = _key_points(sections)
    first_point = key_points[0] if key_points else title
    last_point = key_points[-1] if key_points else title
    causal_spine = [
        _text(section.get("purpose"), _text(section.get("title"), title))
        for section in sections
    ]
    if len(causal_spine) < 2:
        causal_spine = [
            f"Establish what the viewer needs to understand about {title}.",
            f"Connect the evidence to the consequences of {title}.",
        ]
    evidence_progression = key_points or [
        f"Introduce the available source boundary for {title}."
    ]
    data["story_plan"] = {
        "audience": "Curious general viewers seeking an evidence-led explanation.",
        "core_promise": f"Explain why {title} matters and what the evidence supports.",
        "opening_hook": f"Begin with the most consequential unresolved point about {title}.",
        "primary_question": f"What chain of evidence best explains {title}?",
        "causal_spine": causal_spine,
        "tension_or_uncertainty": (
            "Separate what the available sources establish from what remains "
            f"uncertain about {title}."
        ),
        "evidence_progression": evidence_progression,
        "curiosity_gaps": [
            f"What changes once the viewer understands this point: {first_point}"
        ],
        "re_hook_points": [
            f"Return to the primary question before the final evidence step about {title}."
        ],
        "mini_payoffs": [
            f"Resolve one causal step after presenting: {first_point}"
        ],
        "final_payoff": (
            "Resolve the primary question using the evidence ending with: "
            f"{last_point}"
        ),
        "practical_conclusion": f"State what the viewer can responsibly conclude about {title}.",
        "callback": f"Reconnect the conclusion to the opening consequence of {title}.",
        "optional_cta": None,
        "strategy_preset": _strategy_preset(style),
        "strategy_version": "story_strategy_v1",
        "schema_version": 1,
    }
    return data


def upgrade_scene_beat_plan(
    value: Mapping[str, Any],
    outline: Mapping[str, Any],
) -> dict[str, Any]:
    data = deepcopy(dict(value))
    scenes = [
        item
        for item in data.get("scenes", [])
        if isinstance(item, Mapping)
    ]
    if not scenes:
        return data
    if all(isinstance(scene.get("beats"), list) and scene["beats"] for scene in scenes):
        return data

    durations = [max(1, _integer(scene.get("duration_sec_estimate"), 1)) for scene in scenes]
    total_duration = max(
        sum(durations),
        _integer(outline.get("target_duration_sec"), sum(durations)),
    )
    total_beats = _target_beat_count(total_duration, len(scenes))
    counts = _allocate_counts(durations, total_beats)
    global_index = 0
    upgraded: list[dict[str, Any]] = []
    for scene, duration, count in zip(scenes, durations, counts, strict=True):
        scene_data = deepcopy(dict(scene))
        if isinstance(scene_data.get("beats"), list) and scene_data["beats"]:
            global_index += len(scene_data["beats"])
            upgraded.append(scene_data)
            continue
        source_ids = [
            item
            for item in scene_data.get("fact_claim_ids", [])
            if isinstance(item, str) and item.strip()
        ]
        beat_durations = _split_duration(duration, count)
        beats: list[dict[str, Any]] = []
        for local_index, beat_duration in enumerate(beat_durations, start=1):
            global_index += 1
            function = _beat_function(global_index, total_beats)
            start_percent = round(((local_index - 1) / count) * 100)
            end_percent = round((local_index / count) * 100)
            summary = _beat_summary(scene_data, function, local_index, count)
            beats.append(
                {
                    "beat_id": f"beat_{global_index:03d}",
                    "function": function,
                    "summary": summary,
                    "script_range": (
                        f"{_text(scene_data.get('id'), 'scene')}:{start_percent}%-{end_percent}%"
                    ),
                    "visual_intent": _VISUAL_INTENT_BY_FUNCTION[function],
                    "expected_duration_sec": beat_duration,
                    "evidence_requirement": (
                        "Use the listed source anchors and preserve their claim scope."
                        if source_ids
                        else (
                            "Add a source anchor or record an explicit editorial "
                            "evidence decision."
                        )
                    ),
                    "source_ids": source_ids,
                    "re_hook": (
                        "Reconnect this beat to the primary question."
                        if global_index % 4 == 0 and global_index < total_beats
                        else None
                    ),
                    "payoff": (
                        "Resolve the evidence question established by the preceding beats."
                        if function in {"payoff", "conclusion"}
                        else None
                    ),
                    "schema_version": 1,
                }
            )
        scene_data["beats"] = beats
        upgraded.append(scene_data)
    data["scenes"] = upgraded
    return data


def _target_beat_count(total_duration_sec: int, scene_count: int) -> int:
    if 480 <= total_duration_sec <= 600:
        return max(12, min(18, round(total_duration_sec / 40)))
    target = round(total_duration_sec / 45)
    return max(scene_count, min(18, max(1, target)))


def _allocate_counts(durations: list[int], total_count: int) -> list[int]:
    count = len(durations)
    result = [1] * count
    remaining = total_count - count
    if remaining <= 0:
        return result
    total_duration = sum(durations)
    raw = [remaining * duration / total_duration for duration in durations]
    floors = [math.floor(item) for item in raw]
    for index, value in enumerate(floors):
        result[index] += value
    leftover = remaining - sum(floors)
    order = sorted(
        range(count),
        key=lambda index: (raw[index] - floors[index], durations[index], -index),
        reverse=True,
    )
    for index in order[:leftover]:
        result[index] += 1
    return result


def _split_duration(duration: int, count: int) -> list[int]:
    base, remainder = divmod(duration, count)
    if base <= 0:
        return [1] * count
    return [base + (1 if index < remainder else 0) for index in range(count)]


def _beat_function(index: int, total: int) -> str:
    if index == 1:
        return "hook"
    if index == 2:
        return "question"
    if index == total:
        return "conclusion"
    if index == total - 1:
        return "payoff"
    return _BEAT_FUNCTION_SEQUENCE[(index - 1) % len(_BEAT_FUNCTION_SEQUENCE)]


def _beat_summary(
    scene: Mapping[str, Any],
    function: str,
    index: int,
    count: int,
) -> str:
    title = _text(scene.get("title"), "the scene")
    goal = _text(scene.get("narration_goal"), title)
    return f"{function.replace('_', ' ').title()} beat {index}/{count} for {title}: {goal}"


def _strategy_preset(style: str) -> str:
    normalized = style.casefold().replace(" ", "_")
    if "science" in normalized or "document" in normalized:
        return "science_documentary_v1"
    if "educat" in normalized or "explain" in normalized:
        return "educational_explainer_v1"
    if "noir" in normalized or "narrative" in normalized:
        return "narrative_v1"
    return "custom_v1"


def _key_points(sections: list[Mapping[str, Any]]) -> list[str]:
    result: list[str] = []
    for section in sections:
        for value in section.get("key_points", []):
            if isinstance(value, str) and value.strip() and value not in result:
                result.append(value.strip())
    return result


def _text(value: Any, fallback: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def _integer(value: Any, fallback: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return fallback
    return value
