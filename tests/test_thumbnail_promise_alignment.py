"""Check title and thumbnail promises against the underlying content."""

from core.domain.thumbnail_hypotheses import ThumbnailHypothesisSet
from core.production.visuals.thumbnail_hypothesis_planner import (
    build_thumbnail_hypotheses,
)


def test_three_hypotheses_are_revision_bound_and_require_human_review() -> None:
    first = build_thumbnail_hypotheses(
        topic="demo",
        final_script_revision_id="rev_final",
        outline_revision_id="rev_outline",
        story_plan=_story_plan(),
    )
    second = build_thumbnail_hypotheses(
        topic="demo",
        final_script_revision_id="rev_final",
        outline_revision_id="rev_outline",
        story_plan=_story_plan(),
    )

    assert len(first.hypotheses) == 3
    assert first.set_sha256 == second.set_sha256
    assert first.human_review_required is True
    assert first.automated_summary in {"WARNINGS", "REVIEW_REQUIRED"}
    assert all(
        item.automated_signals["subjective_status"] == "REVIEW_REQUIRED"
        for item in first.hypotheses
    )
    assert all(len(item.title) <= 100 for item in first.hypotheses)
    assert all(
        len(item.thumbnail_text.split()) <= 5 for item in first.hypotheses
    )
    assert ThumbnailHypothesisSet.from_dict(first.to_dict()) == first


def test_hypothesis_fingerprint_changes_with_the_approved_promise() -> None:
    baseline = build_thumbnail_hypotheses(
        topic="demo",
        final_script_revision_id="rev_final",
        outline_revision_id="rev_outline",
        story_plan=_story_plan(),
    )
    changed_story = _story_plan()
    changed_story["core_promise"] = (
        "Show which parts of the mechanism remain uncertain."
    )
    changed = build_thumbnail_hypotheses(
        topic="demo",
        final_script_revision_id="rev_final",
        outline_revision_id="rev_outline_next",
        story_plan=changed_story,
    )

    assert changed.set_sha256 != baseline.set_sha256
    assert changed.outline_revision_id == "rev_outline_next"


def _story_plan() -> dict:
    return {
        "audience": "Evidence-minded general viewers",
        "core_promise": "Explain how the documented mechanism changed the outcome.",
        "opening_hook": "The familiar explanation leaves out one decisive record",
        "primary_question": "What does the complete evidence actually show?",
        "causal_spine": [
            "Establish the record",
            "Explain the mechanism",
            "Compare the documented outcome",
        ],
        "tension_or_uncertainty": "The incomplete record supports a simpler story.",
        "evidence_progression": ["Primary source", "Mechanism", "Outcome"],
        "curiosity_gaps": ["Which record changes the interpretation?"],
        "re_hook_points": ["Return to the omitted record."],
        "mini_payoffs": ["Resolve the mechanism."],
        "final_payoff": "The full record supports a narrower causal conclusion.",
        "practical_conclusion": "Preserve the evidence boundary.",
        "callback": "Return to the familiar explanation.",
        "optional_cta": None,
        "strategy_preset": "documentary_v1",
        "strategy_version": "story_strategy_v1",
        "schema_version": 1,
    }
