"""Check visual event timing and coverage of scene narration."""

from core.domain.visual_planning import VisualEventPlan
from core.production.visuals.visual_event_planner import plan_visual_events


def test_visual_event_plan_targets_five_to_ten_second_cadence() -> None:
    durations = [39] * 13 + [33]
    beats = [
        _beat(
            index,
            duration,
            intent=(
                "SOURCE_CALLOUT"
                if index % 5 == 0
                else "RESET_ATTENTION"
                if index % 4 == 0
                else "PROVE"
                if index % 2 == 0
                else "EXPLAIN"
            ),
        )
        for index, duration in enumerate(durations, start=1)
    ]

    plan = plan_visual_events(
        topic="demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scenes",
        scenes=({"scene_id": "scene_one", "beats": beats},),
    )

    metrics = plan.metrics
    assert 5 <= metrics["average_visual_event_cadence_sec"] <= 10
    assert metrics["maximum_static_duration_sec"] <= 10
    assert metrics["planned_beat_coverage_rate"] == 1.0
    assert metrics["asset_beat_coverage_rate"] == 0.0
    assert metrics["branded_card_rate"] <= 0.2
    assert len({event.visual_type for event in plan.events}) >= 6
    assert all(5 <= event.duration_sec <= 10 for event in plan.events)
    assert plan.human_review_required is True
    assert plan.automated_summary == "WARNINGS"
    assert VisualEventPlan.from_dict(plan.to_dict()) == plan


def test_visual_metrics_disclose_unmeasured_asset_and_frame_checks() -> None:
    plan = plan_visual_events(
        topic="demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scenes",
        scenes=(
            {
                "scene_id": "scene_one",
                "beats": [_beat(1, 30, intent="ORIENT")],
            },
        ),
    )

    assert plan.metrics["perceptual_duplicate_rate"] is None
    assert plan.metrics["perceptual_duplicate_method"] == (
        "not_measured_without_assigned_assets"
    )
    assert plan.metrics["subtitle_safe_area_conflict_rate"] is None
    assert plan.metrics["crop_compatibility_rate"] is None
    assert plan.metrics["diversity_formula"]
    assert set(plan.metrics["diversity_components"]) == {
        "type_variety",
        "intent_variety",
        "consecutive_type_control",
        "descriptor_repetition_control",
        "branded_card_balance",
    }
    assert any("artistic quality" in item for item in plan.limitations)


def test_short_event_is_blocked_instead_of_presented_as_target_cadence() -> None:
    plan = plan_visual_events(
        topic="demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scenes",
        scenes=(
            {
                "scene_id": "scene_one",
                "beats": [_beat(1, 4, intent="TRANSITION")],
            },
        ),
    )

    assert plan.automated_summary == "BLOCKED"
    assert plan.metrics["average_visual_event_cadence_sec"] == 4
    assert any("5-10 second target" in item for item in plan.blockers)


def _beat(index: int, duration: int, *, intent: str) -> dict:
    return {
        "beat_id": f"beat_{index:03d}",
        "function": "evidence",
        "summary": f"Develop evidence step {index}.",
        "script_range": f"scene_one:{index}",
        "visual_intent": intent,
        "expected_duration_sec": duration,
        "evidence_requirement": "Use the approved source anchors.",
        "source_ids": ["source_001"],
        "re_hook": None,
        "payoff": None,
        "schema_version": 1,
    }
