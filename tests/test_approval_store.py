from datetime import datetime, timezone

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_approval_service_points_to_existing_revision(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    service = ApprovalService(
        approval_store,
        revision_store,
        DraftStore(output_dir),
        clock=lambda: datetime(2026, 7, 1, 14, 0, tzinfo=timezone.utc),
    )

    approval = service.approve_revision("demo", ref, "rev_001", comment="Looks good")

    assert approval.approved_target_kind == ApprovalTargetKind.REVISION
    assert approval.approved_target_id == "rev_001"
    assert approval_store.load_approval("demo", ref).comment == "Looks good"
    assert (
        output_dir
        / "demo"
        / "text_factory"
        / "artifacts"
        / "outline"
        / "approved.json"
    ).is_file()


def test_approval_service_points_to_current_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content={"title": "Manual edit"},
    )

    approval = ApprovalService(
        ApprovalStore(output_dir),
        revision_store,
        draft_store,
    ).approve_current_draft("demo", ref)

    assert approval.approved_target_kind == ApprovalTargetKind.REVISION
    assert approval.approved_target_id != DRAFT_CURRENT_ID
    approved = revision_store.load_revision(
        "demo",
        ref,
        approval.approved_revision_id,
    )
    assert approved.content == {"title": "Manual edit"}
