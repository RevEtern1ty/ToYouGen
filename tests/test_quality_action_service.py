from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.quality.quality_action_service import QualityActionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_quality_action_service_validates_approved_revision_without_publishing(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_base",
    ).create_revision("demo", ref, "Base script text with enough length.")
    draft_text = "Draft final script text with enough length for validation."
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content=draft_text,
    )
    ApprovalService(approval_store, revision_store, draft_store).approve_current_draft(
        "demo",
        ref,
    )

    result = QualityActionService(
        output_dir,
        revision_store=revision_store,
        draft_store=draft_store,
        approval_store=approval_store,
    ).validate_final_script("demo")

    assert result.target_kind == "revision"
    assert result.target_id != "draft_current"
    assert not (output_dir / "demo" / "script.txt").exists()
    assert (output_dir / "demo" / "text_factory" / "quality_inputs").is_dir()
    assert result.report["validation"]["binding"]["is_current_for_target"] is True
    assert (
        result.report["validation"]["binding"]["report_revision_id"]
        == result.target_id
    )
    assert (
        result.report["validation"]["binding"]["validator_version"]
        == "script-validator-v1"
    )
    assert result.report["fact_check"]["exists"] is False


def test_quality_action_service_fact_checks_revision_target(tmp_path):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    (data_dir / "demo").mkdir(parents=True)
    (data_dir / "demo" / "context.txt").write_text(
        "Napoleon Bonaparte was born in Corsica.",
        encoding="utf-8",
    )
    revision_store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_fact",
    ).create_revision(
        "demo",
        ref,
        "Napoleon Bonaparte was born in Corsica.",
    )

    result = QualityActionService(
        output_dir,
        data_dir,
        revision_store=revision_store,
    ).fact_check_final_script(
        "demo",
        target="revision",
        revision_id=revision.revision_id,
    )

    assert result.target_kind == "revision"
    assert result.target_id == "rev_fact"
    assert result.report["validation"]["binding"]["is_current_for_target"] is True
    assert result.report["fact_check"]["binding"]["is_current_for_target"] is True
    assert result.report["fact_check"]["report"]["verification_scope"] == "offline_local_sources"
