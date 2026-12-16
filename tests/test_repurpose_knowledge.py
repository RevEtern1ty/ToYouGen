"""Verify knowledge extraction and links to approved source content."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from core.application.repurpose.builder_service import _product_title
from core.application.repurpose.knowledge_extractor import KnowledgeExtractor
from core.application.repurpose.knowledge_service import KnowledgeService
from core.application.repurpose.recommendation_service import (
    RecommendationService,
    rank_recommendations,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.quality import ArtifactFactCheckReport
from core.domain.repurpose import KnowledgeType, VerificationStatus, get_recipe
from core.infrastructure.storage.repurpose_store import RepurposeStore


NOW = datetime(2026, 8, 22, 12, 0, tzinfo=timezone.utc)
SCRIPT_SHA = "a" * 64


class WorkspaceFixture:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.data_dir = output_dir.parent / "data"
        self.value = {
            "topic_metadata": {"language": "English"},
            "final_script": {
                "summary": {
                    "approved_revision_id": "revision_final_001",
                    "approved_content_sha256": SCRIPT_SHA,
                }
            },
            "outline": {
                "outline": {
                    "sections": [
                        {
                            "id": "section_campaign",
                            "title": "Campaign context",
                            "purpose": "Explain the campaign context",
                            "key_points": ["Logistics", "Strategy"],
                        }
                    ]
                }
            },
            "scenes": {
                "scene_plan_content_sha256": "b" * 64,
                "scenes": [
                    {
                        "scene_id": f"scene_{index:03d}",
                        "scene": {"fact_claim_ids": [f"claim_{index:03d}"]},
                    }
                    for index in range(1, 13)
                ],
            },
        }

    def get_workspace(self, topic_id: str):
        assert topic_id == "napoleon_1812"
        return SimpleNamespace(to_dict=lambda: deepcopy(self.value))


class VisualFixture:
    def get_workspace(self, topic_id: str):
        assert topic_id == "napoleon_1812"
        return {"scenes": []}


class QualityFixture:
    def __init__(self, report: ArtifactFactCheckReport) -> None:
        self.report = report

    def list_fact_checks(self, topic_id: str, artifact_ref: ArtifactRef):
        assert topic_id == "napoleon_1812"
        assert artifact_ref.kind == ArtifactKind.FINAL_SCRIPT
        return [self.report]


def _report() -> ArtifactFactCheckReport:
    claims = []
    results = []
    for index in range(1, 13):
        claim_id = f"claim_{index:03d}"
        text = f"Napoleon campaign fixture statement {index} occurred in 18{index:02d}."
        claims.append(
            {
                "id": claim_id,
                "text": text,
                "language": "en",
                "detected_dates": [f"18{index:02d}"],
                "detected_entities": ["Napoleon"],
            }
        )
        results.append(
            {
                "claim_id": claim_id,
                "claim": text,
                "verdict": "supported",
                "support_type": "exact",
                "matcher_version": "fixture/1",
                "evidence": [{"source_id": f"source_{index:03d}"}],
            }
        )
    return ArtifactFactCheckReport(
        report_id="fact_report_1812",
        topic_id="napoleon_1812",
        artifact_ref=ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        revision_id="revision_final_001",
        content_sha256=SCRIPT_SHA,
        validator_version="fixture/1",
        created_at="2026-08-22T12:00:00Z",
        status="passed",
        metrics={"claims_checked": 12, "supported": 12},
        details={"claims": claims, "results": results},
    )


def test_extraction_preserves_provenance_reviews_and_truthful_stale(tmp_path: Path) -> None:
    workspace = WorkspaceFixture(tmp_path / "output")
    store = RepurposeStore(output_dir=workspace.output_dir)
    counter = iter(range(1, 20))
    extractor = KnowledgeExtractor(
        workspace_service=workspace,  # type: ignore[arg-type]
        visual_service=VisualFixture(),  # type: ignore[arg-type]
        quality_store=QualityFixture(_report()),  # type: ignore[arg-type]
        store=store,
        clock=lambda: NOW,
        id_factory=lambda prefix: f"{prefix}_{next(counter):04d}",
    )
    catalog = extractor.analyze("napoleon_1812")
    facts = [item for item in catalog.items if item.type == KnowledgeType.FACT]
    events = [item for item in catalog.items if item.type == KnowledgeType.EVENT]
    questions = [item for item in catalog.items if item.type == KnowledgeType.QUESTION]
    people = [item for item in catalog.items if item.type == KnowledgeType.PERSON]
    assert len(facts) == len(events) == len(questions) == 12
    assert len(people) == 1
    assert all(item.source_refs and item.claim_refs and item.scene_refs for item in facts)
    assert all(item.answer and item.verification_status == VerificationStatus.VERIFIED for item in questions)
    assert extractor.analyze("napoleon_1812").revision_id == catalog.revision_id

    knowledge = KnowledgeService(
        extractor=extractor,
        store=store,
        clock=lambda: NOW,
        id_factory=lambda prefix: f"{prefix}_{next(counter):04d}",
    )
    reviewed = knowledge.review_item(
        "napoleon_1812",
        people[0].knowledge_id,
        expected_catalog_revision_id=catalog.revision_id,
        decision="approve",
    )
    assert next(
        item for item in reviewed.items if item.knowledge_id == people[0].knowledge_id
    ).verification_status == VerificationStatus.OVERRIDDEN
    reanalyzed = extractor.analyze("napoleon_1812")
    retained = next(
        item for item in reanalyzed.items if item.knowledge_id == people[0].knowledge_id
    )
    assert retained.verification_status == VerificationStatus.OVERRIDDEN
    assert retained.approval_status == "approved"

    workspace.value["final_script"]["summary"]["approved_revision_id"] = "revision_final_002"
    workspace.value["final_script"]["summary"]["approved_content_sha256"] = "c" * 64
    assert knowledge.catalog_is_stale("napoleon_1812", reanalyzed) is True


def test_tier_one_recommendations_are_explainable_and_strong(tmp_path: Path) -> None:
    workspace = WorkspaceFixture(tmp_path / "output")
    store = RepurposeStore(output_dir=workspace.output_dir)
    extractor = KnowledgeExtractor(
        workspace_service=workspace,  # type: ignore[arg-type]
        visual_service=VisualFixture(),  # type: ignore[arg-type]
        quality_store=QualityFixture(_report()),  # type: ignore[arg-type]
        store=store,
        clock=lambda: NOW,
        id_factory=lambda prefix: f"{prefix}_0001",
    )
    catalog = extractor.analyze("napoleon_1812")
    ranked = rank_recommendations(
        RecommendationService().recommend(
            catalog,
            approved_script=True,
            reusable_visual_count=0,
        )
    )
    by_id = {item["recipe_id"]: item for item in ranked}
    for recipe_id in (
        "fact_card_set",
        "timeline_card_set",
        "timeline_poster",
        "illustrated_mini_guide",
        "quiz_answer_key",
    ):
        assert by_id[recipe_id]["fit"] == "strong"
        assert by_id[recipe_id]["reasons"]
        assert by_id[recipe_id]["reason_details"]
        assert all(
            isinstance(reason["code"], str)
            for reason in by_id[recipe_id]["reason_details"]
        )
        assert by_id[recipe_id]["rule_version"] == "repurpose-recommendations/1"

    blocked = by_id["person_card_set"]
    assert blocked["status"] == "blocked"
    assert blocked["fit"] == "unavailable"
    assert "minimum_items" in blocked["blockers"]
    assert blocked["missing_inputs"][0]["code"] == "minimum_items_missing"


def test_timeline_product_title_does_not_repeat_an_existing_date() -> None:
    recipe = get_recipe("timeline_poster")

    assert _product_title(
        SimpleNamespace(date_label="1812", title="In 1812, the campaign began"),
        recipe,
    ) == "The campaign began"
    assert _product_title(
        SimpleNamespace(date_label="1812", title="The campaign began"),
        recipe,
    ) == "The campaign began"
    assert _product_title(
        SimpleNamespace(date_label="1812", title="1812 - The campaign began"),
        recipe,
    ) == "The campaign began"
    assert _product_title(
        SimpleNamespace(
            date_label="1812",
            title="\u0412 1812 \u0433\u043e\u0434\u0443 \u043d\u0430\u0447\u0430\u043b\u0441\u044f \u043f\u043e\u0445\u043e\u0434",
        ),
        recipe,
    ) == "\u041d\u0430\u0447\u0430\u043b\u0441\u044f \u043f\u043e\u0445\u043e\u0434"


def test_question_copy_uses_claim_language_when_workspace_metadata_is_missing(
    tmp_path: Path,
) -> None:
    workspace = WorkspaceFixture(tmp_path / "output")
    workspace.value["topic_metadata"] = {}
    report = _report()
    for claim in report.details["claims"]:
        claim["language"] = "ru-RU"
    store = RepurposeStore(output_dir=workspace.output_dir)
    extractor = KnowledgeExtractor(
        workspace_service=workspace,  # type: ignore[arg-type]
        visual_service=VisualFixture(),  # type: ignore[arg-type]
        quality_store=QualityFixture(report),  # type: ignore[arg-type]
        store=store,
        clock=lambda: NOW,
        id_factory=lambda prefix: f"{prefix}_ru_0001",
    )

    catalog = extractor.analyze("napoleon_1812")
    questions = [item for item in catalog.items if item.type == KnowledgeType.QUESTION]

    assert questions
    assert all(item.language == "ru-RU" for item in questions)
    assert all(item.title.startswith("\u041a\u0430\u043a\u043e\u0439 \u0444\u0430\u043a\u0442") for item in questions)
    assert all(item.body.startswith("\u0417\u0430\u043f\u0438\u0448\u0438\u0442\u0435") for item in questions)


def test_reanalysis_at_a_later_time_does_not_age_unchanged_knowledge(
    tmp_path: Path,
) -> None:
    workspace = WorkspaceFixture(tmp_path / "output")
    store = RepurposeStore(output_dir=workspace.output_dir)
    current_time = [NOW]
    counter = iter(range(1, 20))
    extractor = KnowledgeExtractor(
        workspace_service=workspace,  # type: ignore[arg-type]
        visual_service=VisualFixture(),  # type: ignore[arg-type]
        quality_store=QualityFixture(_report()),  # type: ignore[arg-type]
        store=store,
        clock=lambda: current_time[0],
        id_factory=lambda prefix: f"{prefix}_{next(counter):04d}",
    )
    first = extractor.analyze("napoleon_1812")
    current_time[0] = NOW + timedelta(days=1)

    second = extractor.analyze("napoleon_1812")

    assert second.revision_id == first.revision_id
    assert [item.updated_at for item in second.items] == [
        item.updated_at for item in first.items
    ]
