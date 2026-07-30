from core.application.artifacts.restore_service import ArtifactRestoreService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_restore_service_creates_restored_revision_and_approval(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    original = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_original",
    ).create_revision("demo", ref, {"title": "Original"})
    restored_service = ArtifactRestoreService(
        revision_store,
        approval_store,
        draft_store,
        revision_service=ArtifactRevisionService(
            revision_store,
            id_factory=lambda: "rev_restored",
        ),
    )

    restored, approval = restored_service.restore_revision("demo", ref, original.revision_id)

    assert restored.revision_id == "rev_restored"
    assert restored.source == RevisionSource.RESTORED
    assert restored.parent_revision_id == "rev_original"
    assert restored.content == {"title": "Original"}
    assert restored.metadata == {"restored_from_revision_id": "rev_original"}
    assert approval is not None
    assert approval.approved_target_kind == ApprovalTargetKind.REVISION
    assert approval.approved_target_id == "rev_restored"
