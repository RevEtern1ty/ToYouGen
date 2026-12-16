"""Check automatic and manual dimensions of the editorial rubric."""

import pytest

from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.quality import QualityActionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.config.generation_config import ContentQualityConfig
from core.domain.editorial import EDITORIAL_DIMENSIONS, EditorialRubric
from core.production.content.content_quality_analyzer import (
    analyze_content_quality,
)
from core.production.content.editorial_rubric import (
    build_editorial_rubric,
    extract_source_anchors,
    strip_source_anchors,
)
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


FINAL_SCRIPT = ArtifactRef(ArtifactKind.FINAL_SCRIPT)


def test_rubric_exposes_every_dimension_without_automatic_creative_pass() -> None:
    rubric = build_editorial_rubric(
        _healthy_metrics(),
        story_plan={
            "core_promise": "Explain the documented causal chain.",
            "opening_hook": "The outcome contradicts the common assumption.",
            "causal_spine": ["Context", "Evidence", "Consequence"],
            "final_payoff": "Resolve the primary question.",
            "practical_conclusion": "State the supported conclusion.",
            "callback": "Return to the opening contradiction.",
        },
        beats=(
            {"beat_id": "beat_001", "visual_intent": "ORIENT"},
            {"beat_id": "beat_002", "visual_intent": "PROVE"},
        ),
        source_anchors=(
            {"source_id": "source_001", "valid": True},
        ),
    )

    assert tuple(item.dimension_id for item in rubric.dimensions) == (
        EDITORIAL_DIMENSIONS
    )
    assert rubric.human_review_required is True
    assert rubric.automated_summary == "REVIEW_REQUIRED"
    assert all(
        item.status != "PASS"
        for item in rubric.dimensions
        if item.assessment_scope == "human_judgment"
    )
    assert EditorialRubric.from_dict(rubric.to_dict()) == rubric


def test_rubric_surfaces_objective_blockers_and_keeps_remediation() -> None:
    metrics = _healthy_metrics()
    metrics.update(
        {
            "duplicate_scene_count": 1,
            "contradicted_claim_count": 1,
            "extraction_suspicious": True,
        }
    )
    rubric = build_editorial_rubric(
        metrics,
        source_anchors=(
            {"source_id": "missing", "valid": False},
        ),
    )

    by_id = {item.dimension_id: item for item in rubric.dimensions}
    assert rubric.automated_summary == "BLOCKED"
    assert by_id["scene_necessity"].status == "BLOCKER"
    assert by_id["evidence_integration"].status == "BLOCKER"
    assert by_id["source_coverage"].status == "BLOCKER"
    assert all(item.explanation and item.remediation for item in rubric.dimensions)


def test_source_anchors_have_exact_offsets_and_are_removed_from_viewer_text() -> None:
    content = (
        "A documented claim [source:source_001] remains readable.\n"
        "A second claim [source:missing] follows."
    )
    anchors = extract_source_anchors(content, {"source_001"})

    assert [content[item["start_char"] : item["end_char"]] for item in anchors] == [
        "[source:source_001]",
        "[source:missing]",
    ]
    assert [item["valid"] for item in anchors] == [True, False]
    assert strip_source_anchors(content) == (
        "A documented claim remains readable.\nA second claim follows."
    )


def test_content_analysis_persists_rubric_and_source_anchor_contract() -> None:
    content = (
        "Scene 1: Opening\n"
        "Imagine a documented event. The record describes the event clearly. "
        "[source:source_001]\n\n"
        "Scene 2: Conclusion\n"
        "Finally, this conclusion answers the opening question using the record."
    )
    analysis = analyze_content_quality(
        content,
        config=ContentQualityConfig(
            require_transitions=False,
            min_factual_claims_per_100_words=0,
        ),
        target_duration_sec=60,
        scene_mode="fixed",
        fixed_scene_count=2,
        max_scenes=2,
        evidence_items=[],
        valid_source_ids={"source_001"},
        story_plan={"causal_spine": ["Context", "Conclusion"]},
        story_beats=(
            {"beat_id": "beat_001", "visual_intent": "ORIENT"},
            {"beat_id": "beat_002", "visual_intent": "PROVE"},
        ),
    )

    rubric = EditorialRubric.from_dict(analysis.editorial_rubric)
    assert rubric.human_review_required is True
    assert analysis.source_anchors[0]["source_id"] == "source_001"
    assert analysis.source_anchors[0]["valid"] is True


def test_editorial_review_is_complete_revision_bound_and_auditable(tmp_path) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    (data_dir / "demo").mkdir(parents=True)
    revision_store = RevisionStore(output_dir)
    revisions = ArtifactRevisionService(revision_store)
    revision = revisions.create_generated_revision(
        "demo",
        FINAL_SCRIPT,
        (
            "Scene 1: Opening\nImagine one documented event with a clear question.\n\n"
            "Scene 2: Conclusion\nFinally, the conclusion answers that question.\n"
        ),
    )
    service = QualityActionService(
        data_dir=data_dir,
        output_dir=output_dir,
        revision_store=revision_store,
    )
    report = service.analyze_content_quality(
        "demo",
        FINAL_SCRIPT,
        revision.revision_id,
    )
    checklist = [
        {
            "dimension_id": dimension_id,
            "acknowledged": True,
            "note": f"Reviewed {dimension_id} against the current script.",
        }
        for dimension_id in EDITORIAL_DIMENSIONS
    ]

    review = service.save_editorial_review(
        "demo",
        revision_id=revision.revision_id,
        content_sha256=revision.content_sha256,
        operator_id="editor@example.com",
        decision="REVISIONS_REQUIRED",
        notes="The conclusion needs a clearer evidence callback.",
        checklist=checklist,
    )

    assert review.revision_id == report.revision_id
    assert review.content_sha256 == report.content_sha256
    assert review.decision == "REVISIONS_REQUIRED"
    assert len(review.checklist) == len(EDITORIAL_DIMENSIONS)
    status = service.editorial_review_status(
        "demo",
        revision_id=revision.revision_id,
        content_sha256=revision.content_sha256,
    )
    assert status["available"] is True
    assert status["stale"] is False
    assert status["review"]["operator_id"] == "editor@example.com"

    with pytest.raises(ValidationError, match="does not match the current rubric"):
        service.save_editorial_review(
            "demo",
            revision_id=revision.revision_id,
            content_sha256=revision.content_sha256,
            operator_id="editor@example.com",
            decision="APPROVED",
            notes="Incomplete review must not pass.",
            checklist=checklist[:-1],
        )


def _healthy_metrics() -> dict:
    return {
        "hook_present": True,
        "promise_present": True,
        "scene_count": 3,
        "scene_word_counts": [100, 100, 100],
        "duplicate_scene_count": 0,
        "repeated_sentence_count": 0,
        "repeated_ngram_count": 0,
        "transition_ratio": 1.0,
        "unsupported_claim_count": 0,
        "contradicted_claim_count": 0,
        "extraction_suspicious": False,
        "terminology_density": 0.05,
        "excessive_terminology": False,
        "estimated_duration_sec": 120,
        "target_duration_sec": 120,
        "duration_delta_ratio": 0.0,
        "words_per_minute": 150,
        "curiosity_gap_opened": True,
        "payoff_present": True,
        "conclusion_present": True,
        "locale_requested": "en",
        "locale_detected": "en",
        "distinct_word_count": 120,
    }
