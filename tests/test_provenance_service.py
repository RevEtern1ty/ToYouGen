from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.export_service import ExportService
from core.application.artifacts.restore_service import ArtifactRestoreService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.provenance import ProvenanceEvent
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_editor_actions_write_provenance_events(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    provenance_store = ProvenanceStore(output_dir)
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_final",
    ).create_revision("demo", ref, "Base script.")

    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content="Manual script.",
    )
    ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_current_draft("demo", ref)
    restored, _ = ArtifactRestoreService(
        revision_store,
        approval_store,
        draft_store,
    ).restore_revision("demo", ref, revision.revision_id)
    ExportService(
        output_dir,
        revision_store,
        draft_store,
        approval_store,
    ).export_final_script("demo", export_format="txt")

    events = provenance_store.list_events("demo")
    event_types = [event.event_type for event in events]

    assert "artifact_draft_saved" in event_types
    assert "artifact_approved" in event_types
    assert "artifact_restored" in event_types
    assert "artifact_exported" in event_types
    draft_event = next(event for event in events if event.event_type == "artifact_draft_saved")
    assert draft_event.from_id == revision.revision_id
    assert draft_event.to_id == DRAFT_CURRENT_ID
    restore_event = next(event for event in events if event.event_type == "artifact_restored")
    assert restore_event.from_id == revision.revision_id
    assert restore_event.to_id == restored.revision_id


def test_provenance_event_rejects_non_string_links():
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)

    try:
        ProvenanceEvent(
            event_id="evt_1",
            event_type="artifact_exported",
            topic="demo",
            artifact_ref=ref,
            actor="user",
            timestamp="2026-01-01T00:00:00Z",
            from_id=1,
        )
    except TypeError:
        return

    raise AssertionError("expected non-string from_id to be rejected")
