"""Verify approval record persistence and target identity."""

from datetime import datetime, timezone

import pytest

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.errors import ArtifactConflictError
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
    assert service.get_approved_artifact("demo", ref).revision_id == "rev_001"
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


def test_approval_rejects_draft_changed_during_materialization(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision_service = ArtifactRevisionService(revision_store)
    base = revision_service.create_generated_revision(
        "demo",
        ref,
        {"title": "Generated"},
    )
    draft_service = ArtifactDraftService(
        draft_store,
        revision_store,
        approval_store=approval_store,
    )
    draft = draft_service.create_draft_from_revision(
        "demo",
        ref,
        base.revision_id,
        content={"title": "First edit"},
    )
    service = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
        revision_service=revision_service,
        draft_service=draft_service,
    )
    create_revision = revision_service.create_revision

    def create_then_race(*args, **kwargs):
        revision = create_revision(*args, **kwargs)
        draft_service.save_draft(
            "demo",
            ref,
            {"title": "Concurrent edit"},
            expected_current_content_sha256=draft.current_content_sha256,
        )
        return revision

    monkeypatch.setattr(
        revision_service,
        "create_revision",
        create_then_race,
    )

    with pytest.raises(ArtifactConflictError, match="changed before approval"):
        service.approve_draft(
            "demo",
            ref,
            expected_current_content_sha256=draft.current_content_sha256,
        )

    assert not approval_store.approval_path("demo", ref).exists()
    assert draft_service.get_current_draft("demo", ref).content == {
        "title": "Concurrent edit"
    }
