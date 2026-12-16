"""Check story structure and beat planning for generated content."""

from core.production.content.text_generation.models import (
    OutlineDocument,
    ScenesDocument,
)
from core.production.content.text_generation.story_planning import (
    upgrade_outline_story_plan,
    upgrade_scene_beat_plan,
)
from core.production.content.text_generation.validators import (
    validate_outline,
    validate_scenes_against_outline,
)


def test_story_plan_carries_promise_spine_hooks_and_payoff() -> None:
    upgraded = upgrade_outline_story_plan(_outline(duration=540))
    plan = upgraded["story_plan"]

    assert plan["schema_version"] == 1
    assert plan["strategy_version"] == "story_strategy_v1"
    assert plan["core_promise"]
    assert plan["opening_hook"]
    assert plan["primary_question"]
    assert len(plan["causal_spine"]) >= 2
    assert plan["re_hook_points"]
    assert plan["mini_payoffs"]
    assert plan["final_payoff"]
    assert plan["practical_conclusion"]
    validate_outline(
        OutlineDocument.from_dict(upgraded),
        expected_topic="demo",
        require_story_plan=True,
    )


def test_typical_eight_to_ten_minute_plan_contains_twelve_to_eighteen_beats() -> None:
    outline_data = upgrade_outline_story_plan(_outline(duration=540))
    scene_data = upgrade_scene_beat_plan(_scenes(duration=540), outline_data)
    outline = OutlineDocument.from_dict(outline_data)
    scenes = ScenesDocument.from_dict(scene_data)

    beats = [beat for scene in scenes.scenes for beat in scene.beats]
    assert 12 <= len(beats) <= 18
    assert sum(beat.expected_duration_sec for beat in beats) == 540
    assert all(beat.script_range for beat in beats)
    assert all(beat.visual_intent for beat in beats)
    assert all(beat.evidence_requirement for beat in beats)
    assert any(beat.re_hook for beat in beats)
    assert any(beat.payoff for beat in beats)
    validate_scenes_against_outline(
        scenes,
        outline,
        require_story_plan=True,
        require_beats=True,
    )


def test_legacy_outline_and_scene_plan_remain_readable() -> None:
    outline = OutlineDocument.from_dict(_outline(duration=180))
    scenes = ScenesDocument.from_dict(_scenes(duration=180))

    assert outline.story_plan is None
    assert scenes.scenes[0].beats == []
    validate_scenes_against_outline(scenes, outline)


def test_story_upgrade_is_deterministic_and_preserves_existing_contract() -> None:
    first_outline = upgrade_outline_story_plan(_outline(duration=540))
    second_outline = upgrade_outline_story_plan(first_outline)
    first_scenes = upgrade_scene_beat_plan(_scenes(duration=540), first_outline)
    second_scenes = upgrade_scene_beat_plan(first_scenes, first_outline)

    assert first_outline == second_outline
    assert first_scenes == second_scenes


def _outline(*, duration: int) -> dict:
    return {
        "topic": "demo",
        "title": "Evidence and Consequence",
        "language": "en",
        "target_duration_sec": duration,
        "style": "science_documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Context",
                "purpose": "Establish the documented context.",
                "key_points": ["The source establishes the initial condition."],
                "estimated_duration_sec": duration // 3,
            },
            {
                "id": "section_002",
                "title": "Evidence",
                "purpose": "Follow the causal evidence.",
                "key_points": ["A second source constrains the causal claim."],
                "estimated_duration_sec": duration // 3,
            },
            {
                "id": "section_003",
                "title": "Payoff",
                "purpose": "Resolve the primary question.",
                "key_points": ["The conclusion stays within the evidence scope."],
                "estimated_duration_sec": duration - 2 * (duration // 3),
            },
        ],
    }


def _scenes(*, duration: int) -> dict:
    base = duration // 3
    durations = [base, base, duration - (2 * base)]
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": f"scene_{index:03d}",
                "section_id": f"section_{index:03d}",
                "order": index,
                "title": title,
                "narration_goal": goal,
                "narration": "",
                "duration_sec_estimate": durations[index - 1],
                "visual_summary": f"Evidence-led visual direction for {title}.",
                "mood": "documentary",
                "image_count": 4,
                "fact_claim_ids": [f"source_{index:03d}"],
                "status": "planned",
            }
            for index, (title, goal) in enumerate(
                (
                    ("Context", "Establish the source boundary."),
                    ("Evidence", "Explain the causal evidence."),
                    ("Payoff", "Resolve the primary question."),
                ),
                start=1,
            )
        ],
    }
