"""Schedule visual changes against scene content and timing."""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

from core.domain.story import StoryBeat
from core.domain.visual_planning import VisualEvent, VisualEventPlan
from exceptions.validation import ValidationError


_TARGET_CADENCE_SEC = 7.5
_MIN_CADENCE_SEC = 5.0
_MAX_CADENCE_SEC = 10.0
_TYPE_CYCLE = {
    "EXPLAIN": ("diagram", "macro_detail", "ui_demo_capture"),
    "PROVE": (
        "source_excerpt",
        "archival_or_photographic_texture",
        "macro_detail",
    ),
    "ORIENT": ("map", "scene_specific_motif", "timeline"),
    "EMOTION": (
        "archival_or_photographic_texture",
        "macro_detail",
        "scene_specific_motif",
    ),
    "RESET_ATTENTION": (
        "kinetic_text_emphasis",
        "scene_specific_motif",
        "macro_detail",
    ),
    "COMPARE": ("chart", "diagram", "source_excerpt"),
    "TIMELINE": ("timeline", "source_excerpt", "map"),
    "SOURCE_CALLOUT": ("source_excerpt", "macro_detail", "diagram"),
    "DATA": ("chart", "diagram", "source_excerpt"),
    "TRANSITION": (
        "scene_specific_motif",
        "branded_card",
        "macro_detail",
        "kinetic_text_emphasis",
        "diagram",
    ),
}
_MOTION_BY_TYPE = {
    "archival_or_photographic_texture": "subtle_motion",
    "kinetic_text_emphasis": "kinetic",
    "ui_demo_capture": "native_motion",
    "scene_specific_motif": "subtle_motion",
}


def plan_visual_events(
    *,
    topic: str,
    final_script_revision_id: str,
    scene_plan_revision_id: str,
    scenes: Sequence[Mapping[str, Any]],
) -> VisualEventPlan:
    events: list[VisualEvent] = []
    beat_ids: list[str] = []
    cursor = 0.0
    global_event_index = 0
    for scene in scenes:
        scene_id = _required_text(scene.get("scene_id"), "scene_id")
        raw_beats = scene.get("beats")
        if not isinstance(raw_beats, list) or not raw_beats:
            raise ValidationError(
                f"approved story beats are required for visual planning: {scene_id}"
            )
        for raw_beat in raw_beats:
            try:
                beat = StoryBeat.from_dict(raw_beat)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"story beat is invalid for visual planning: {scene_id}"
                ) from exc
            beat_ids.append(beat.beat_id)
            durations = _event_durations(float(beat.expected_duration_sec))
            for local_index, duration in enumerate(durations, start=1):
                global_event_index += 1
                visual_type = _visual_type(
                    beat.visual_intent,
                    local_index,
                    global_event_index,
                )
                end = round(cursor + duration, 4)
                events.append(
                    VisualEvent(
                        event_id=f"visual_event_{global_event_index:04d}",
                        beat_id=beat.beat_id,
                        scene_id=scene_id,
                        intent=beat.visual_intent,
                        visual_type=visual_type,
                        start_sec=round(cursor, 4),
                        end_sec=end,
                        duration_sec=round(end - cursor, 4),
                        description=(
                            f"{beat.summary} Visual step {local_index} of "
                            f"{len(durations)}."
                        ),
                        event_purpose=_event_purpose(
                            beat.visual_intent,
                            local_index,
                            len(durations),
                        ),
                        motion_mode=_MOTION_BY_TYPE.get(visual_type, "static"),
                        source_ids=beat.source_ids,
                    )
                )
                cursor = end
    if not events:
        raise ValidationError("visual event plan requires at least one story beat")
    if len(beat_ids) != len(set(beat_ids)):
        raise ValidationError("story beat IDs must be unique across the visual plan")
    metrics = _metrics(events, beat_ids)
    blockers: list[str] = []
    warnings: list[str] = []
    cadence = metrics["average_visual_event_cadence_sec"]
    if not _MIN_CADENCE_SEC <= cadence <= _MAX_CADENCE_SEC:
        blockers.append("Average visual event cadence is outside the 5-10 second target.")
    if metrics["maximum_static_duration_sec"] > _MAX_CADENCE_SEC:
        blockers.append(
            "A static visual event exceeds 10 seconds without an explicit hold reason."
        )
    if metrics["planned_beat_coverage_rate"] < 1.0:
        blockers.append("One or more story beats have no planned visual event.")
    if metrics["asset_beat_coverage_rate"] < 1.0:
        warnings.append(
            "Planned events are not asset assignments; approved asset coverage "
            "must be reviewed separately."
        )
    if metrics["branded_card_rate"] > 0.2:
        warnings.append(
            "Branded cards exceed 20% of planned events and should be reduced to anchors."
        )
    if metrics["perceptual_duplicate_rate"] is None:
        warnings.append(
            "Perceptual duplicate rate is not measured until event assets are assigned."
        )
    if metrics["subtitle_safe_area_conflict_rate"] is None:
        warnings.append(
            "Subtitle safe-area conflict requires composed-frame inspection."
        )
    if metrics["crop_compatibility_rate"] is None:
        warnings.append(
            "Crop compatibility requires asset-specific multi-format inspection."
        )
    summary = "BLOCKED" if blockers else "WARNINGS" if warnings else "REVIEW_REQUIRED"
    return VisualEventPlan(
        topic=topic,
        final_script_revision_id=final_script_revision_id,
        scene_plan_revision_id=scene_plan_revision_id,
        events=tuple(events),
        metrics=metrics,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        automated_summary=summary,
        human_review_required=True,
        limitations=(
            "Cadence and type variety are structural indicators, not a judgment "
            "of artistic quality or viewer impact.",
            "A human editor must confirm that each event is meaningful, accurate, "
            "safe for subtitles, and compatible with intended crops.",
        ),
    )


def unavailable_visual_event_plan(reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "reason": reason,
        "human_review_required": True,
        "limitations": [
            "A visual event plan cannot be inferred without approved story beats."
        ],
    }


def _event_durations(duration_sec: float) -> tuple[float, ...]:
    if duration_sec <= 0:
        raise ValidationError("story beat duration must be positive")
    if duration_sec < _MIN_CADENCE_SEC:
        return (round(duration_sec, 4),)
    minimum_count = math.ceil(duration_sec / _MAX_CADENCE_SEC)
    maximum_count = max(1, math.floor(duration_sec / _MIN_CADENCE_SEC))
    target_count = max(1, round(duration_sec / _TARGET_CADENCE_SEC))
    count = min(max(target_count, minimum_count), maximum_count)
    part = duration_sec / count
    durations = [round(part, 4) for _ in range(count)]
    durations[-1] = round(duration_sec - sum(durations[:-1]), 4)
    return tuple(durations)


def _visual_type(intent: str, local_index: int, global_index: int) -> str:
    choices = _TYPE_CYCLE[intent]
    return choices[(local_index + global_index - 2) % len(choices)]


def _event_purpose(intent: str, index: int, count: int) -> str:
    phase = "establish" if index == 1 else "resolve" if index == count else "develop"
    return f"{phase.capitalize()} the {intent.lower().replace('_', ' ')} intent."


def _metrics(
    events: Sequence[VisualEvent],
    beat_ids: Sequence[str],
) -> dict[str, Any]:
    total_duration = round(events[-1].end_sec - events[0].start_sec, 4)
    event_count = len(events)
    event_types = [item.visual_type for item in events]
    intents = [item.intent for item in events]
    planned_beats = {item.beat_id for item in events}
    asset_beats = {
        item.beat_id for item in events if item.asset_revision_id is not None
    }
    unique_beats = set(beat_ids)
    duplicate_descriptors = event_count - len(
        {
            (item.scene_id, item.beat_id, item.visual_type, item.event_purpose)
            for item in events
        }
    )
    consecutive_same_type_count = sum(
        current == previous
        for previous, current in zip(event_types, event_types[1:])
    )
    motion_count = sum(item.motion_mode != "static" for item in events)
    branded_count = event_types.count("branded_card")
    diversity_components = {
        "type_variety": round(
            min(1.0, len(set(event_types)) / min(6, event_count)),
            4,
        ),
        "intent_variety": round(
            min(1.0, len(set(intents)) / min(6, event_count)),
            4,
        ),
        "consecutive_type_control": round(
            1.0 - consecutive_same_type_count / max(1, event_count - 1),
            4,
        ),
        "descriptor_repetition_control": round(
            1.0 - duplicate_descriptors / event_count,
            4,
        ),
        "branded_card_balance": round(
            1.0 - max(0.0, branded_count / event_count - 0.2) / 0.8,
            4,
        ),
    }
    diversity_score = round(
        sum(diversity_components.values())
        / len(diversity_components)
        * 100,
        2,
    )
    static_durations = [
        item.duration_sec for item in events if item.motion_mode == "static"
    ]
    return {
        "total_duration_sec": total_duration,
        "event_count": event_count,
        "beat_count": len(unique_beats),
        "average_visual_event_cadence_sec": round(total_duration / event_count, 4),
        "maximum_static_duration_sec": max(static_durations, default=0.0),
        "exact_descriptor_duplicate_rate": round(
            duplicate_descriptors / event_count,
            4,
        ),
        "perceptual_duplicate_rate": None,
        "perceptual_duplicate_method": "not_measured_without_assigned_assets",
        "consecutive_same_type_count": consecutive_same_type_count,
        "motion_presence_rate": round(motion_count / event_count, 4),
        "subtitle_safe_area_conflict_rate": None,
        "crop_compatibility_rate": None,
        "planned_beat_coverage_rate": round(
            len(planned_beats) / max(1, len(unique_beats)),
            4,
        ),
        "asset_beat_coverage_rate": round(
            len(asset_beats) / max(1, len(unique_beats)),
            4,
        ),
        "branded_card_rate": round(branded_count / event_count, 4),
        "diversity_score": diversity_score,
        "diversity_components": diversity_components,
        "diversity_formula": "unweighted mean of five disclosed 0-1 components",
    }


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value
