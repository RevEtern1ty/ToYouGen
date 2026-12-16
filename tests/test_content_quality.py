"""Exercise content scoring and feedback for generated scripts."""

from core.application.artifacts.revision_service import (
    ArtifactRevisionService,
)
from core.application.quality import QualityActionService
from core.application.jobs import GenerationJobApplication
from core.application.sources import SourceService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.config.generation_config import ContentQualityConfig
from core.domain.quality import ContentQualityReport
from core.infrastructure.storage.quality_report_store import QualityReportStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.content_quality_analyzer import (
    analyze_content_quality,
)
from core.production.content.text_generation.prompt_builder import (
    build_outline_prompt_variables,
)
from core.production.content.script_fact_check.evidence_matcher import (
    match_claim_to_evidence,
)
from core.production.content.script_fact_check.models import Claim


FINAL_SCRIPT = ArtifactRef(ArtifactKind.FINAL_SCRIPT)


def test_deterministic_analyzer_blocks_structural_and_reference_defects():
    scene = (
        "TODO Imagine 42 identical facts without proof. "
        "This repeated sentence has enough words to be counted. "
        "This repeated sentence has enough words to be counted. "
        "[source:source_missing]"
    )
    content = (
        f"Title: Demo\n\nScene 1: One\n{scene}\n\n"
        f"Scene 2: Two\n{scene}\n"
    )

    analysis = analyze_content_quality(
        content,
        config=ContentQualityConfig(
            require_conclusion=False,
            require_transitions=False,
            min_factual_claims_per_100_words=0,
        ),
        target_duration_sec=60,
        scene_mode="fixed",
        fixed_scene_count=2,
        max_scenes=2,
        evidence_items=[],
        valid_source_ids=set(),
    )

    assert analysis.status == "blocked"
    assert any("Duplicate scene" in item for item in analysis.blockers)
    assert any("placeholders" in item for item in analysis.blockers)
    assert any("Unknown source IDs" in item for item in analysis.blockers)
    assert analysis.metrics["scene_count"] == 2
    assert analysis.metrics["duplicate_scene_count"] == 1
    assert analysis.metrics["repeated_sentence_count"] >= 1
    assert analysis.metrics["invalid_source_ref_count"] == 1


def test_quality_service_binds_report_to_revision_and_local_evidence(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_dir = data_dir / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "context.txt").write_text(
        "Apollo 11 landed on the Moon in 1969.\n",
        encoding="utf-8",
    )
    source = SourceService(data_dir=data_dir).add_paste(
        "demo",
        title="Mission record",
        content="Apollo 11 landed on the Moon in 1969.",
        trust="high",
    )
    revision_store = RevisionStore(output_dir)
    revision = ArtifactRevisionService(revision_store).create_generated_revision(
        "demo",
        FINAL_SCRIPT,
        (
            "Title: Apollo 11\n\n"
            "Scene 1: Opening\n"
            "Imagine the Moon in 1969. Apollo 11 landed on the Moon in 1969. "
            f"[source:{source['source_id']}]\n\n"
            "Scene 2: Conclusion\n"
            "Finally, the mission returned the crew safely to Earth.\n"
        ),
        provider="test",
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

    assert report.revision_id == revision.revision_id
    assert report.content_sha256 == revision.content_sha256
    assert report.status in {"passed", "warning"}
    assert report.metrics["invalid_source_ref_count"] == 0
    assert report.metrics["scene_count"] == 2
    assert any(
        result["support_type"] in {"direct", "partial"}
        for result in report.evidence
    )
    stored = QualityReportStore(output_dir).list_content_quality(
        "demo",
        FINAL_SCRIPT,
    )
    assert stored == [report]
    assert ContentQualityReport.from_dict(report.to_dict()) == report


def test_quality_report_becomes_stale_for_a_different_revision(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    (data_dir / "demo").mkdir(parents=True)
    revision_store = RevisionStore(output_dir)
    revisions = ArtifactRevisionService(revision_store)
    first = revisions.create_generated_revision(
        "demo",
        FINAL_SCRIPT,
        "Scene 1: Opening\nImagine one documented event.\n",
    )
    service = QualityActionService(
        data_dir=data_dir,
        output_dir=output_dir,
        revision_store=revision_store,
    )
    service.analyze_content_quality("demo", FINAL_SCRIPT, first.revision_id)
    second = revisions.create_generated_revision(
        "demo",
        FINAL_SCRIPT,
        "Scene 1: Opening\nImagine a changed documented event.\n",
    )

    status = service.content_quality_status(
        "demo",
        FINAL_SCRIPT,
        revision_id=second.revision_id,
        content_sha256=second.content_sha256,
    )

    assert status["available"] is True
    assert status["stale"] is True
    assert status["stale_reason"] == "CONTENT_QUALITY_OUTDATED"


def test_content_quality_job_runs_without_paid_provider(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    (data_dir / "demo").mkdir(parents=True)
    revision_store = RevisionStore(output_dir)
    revision = ArtifactRevisionService(revision_store).create_generated_revision(
        "demo",
        FINAL_SCRIPT,
        (
            "Scene 1: Opening\n"
            "Imagine a documented event with a clear conclusion.\n"
        ),
        provider="mock",
    )
    quality = QualityActionService(
        data_dir=data_dir,
        output_dir=output_dir,
        revision_store=revision_store,
    )
    jobs = GenerationJobApplication(
        data_dir=data_dir,
        output_dir=output_dir,
        quality_service=quality,
    )

    queued = jobs.submit_content_quality(
        "demo",
        FINAL_SCRIPT,
        revision.revision_id,
        auto_start=False,
    )
    completed = jobs.execute_queued_job(queued.job_id)

    assert completed.status.value == "SUCCEEDED"
    reports = QualityReportStore(output_dir).list_content_quality(
        "demo",
        FINAL_SCRIPT,
    )
    assert len(reports) == 1
    assert len(reports[0].report_id) == len("content_") + 20


def test_quality_prompt_profile_uses_preset_and_safe_custom_fallback():
    configured = build_outline_prompt_variables(
        topic="demo",
        context_text="Context.",
        facts_text="Evidence.",
        config={
            "script": {
                "quality": {
                    "target_audience": "curious adults",
                    "style_preset": "noir_narrative",
                    "pacing": "slow",
                }
            }
        },
    )["profile_block"]
    fallback = build_outline_prompt_variables(
        topic="demo",
        context_text="Context.",
        facts_text="Evidence.",
        config={"script": {"quality": {"style_preset": "unknown"}}},
    )["profile_block"]

    assert "Target audience: curious adults" in configured
    assert "Style preset: noir_narrative" in configured
    assert "Never treat model output" in configured
    assert "Style preset: custom" in fallback
    assert "without adding an implicit brand" in fallback


def test_non_factual_evidence_classes_are_explicit():
    opinion = Claim(
        id="claim_001",
        text="The blue design feels calmer to this reviewer.",
        reason="manual classification",
        priority="low",
        search_query="",
        claim_class="opinion",
    )
    creative = Claim(
        id="claim_002",
        text="Night wrapped the city in a velvet coat.",
        reason="manual classification",
        priority="low",
        search_query="",
        claim_class="creative",
    )

    assert match_claim_to_evidence(opinion, []).support_type == "opinion"
    assert match_claim_to_evidence(creative, []).support_type == "creative"
