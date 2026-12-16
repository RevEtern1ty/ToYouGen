"""Exercise revision history, comparison and restoration rules."""

import pytest

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.history_service import ArtifactHistoryService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.draft import DraftValidationState
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_history_lists_compares_and_restores_revision_as_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    revision_ids = iter(("rev_001", "rev_002"))
    revisions = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: next(revision_ids),
    )
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    first = revisions.create_generated_revision(
        "demo",
        ref,
        {"title": "First"},
    )
    second = revisions.create_generated_revision(
        "demo",
        ref,
        {"title": "Second"},
    )
    history = ArtifactHistoryService(revision_store, draft_store)

    listed = history.list_revisions("demo", ref)
    compared = history.compare_revisions(
        "demo",
        ref,
        first.revision_id,
        second.revision_id,
    )
    restored = history.restore_revision_as_draft(
        "demo",
        ref,
        first.revision_id,
    )

    assert [item.revision_id for item in listed] == ["rev_001", "rev_002"]
    assert compared.changed is True
    assert "-  \"title\": \"First\"" in compared.diff
    assert "+  \"title\": \"Second\"" in compared.diff
    assert restored.base_revision_id == first.revision_id
    assert restored.content == first.content


def test_upstream_approval_marks_downstream_approval_and_draft_stale(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    revisions = ArtifactRevisionService(revision_store)
    drafts = ArtifactDraftService(draft_store, revision_store)
    approvals = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
        draft_service=drafts,
    )
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    plan_ref = ArtifactRef(ArtifactKind.SCENE_PLAN)
    outline = revisions.create_generated_revision(
        "demo",
        outline_ref,
        {"title": "Outline"},
    )
    plan = revisions.create_generated_revision(
        "demo",
        plan_ref,
        {"scenes": []},
    )
    approvals.approve_revision("demo", plan_ref, plan.revision_id)
    drafts.create_draft_from_revision("demo", plan_ref, plan.revision_id)

    approvals.approve_revision("demo", outline_ref, outline.revision_id)

    stale_approval = approval_store.load_approval("demo", plan_ref)
    stale_draft = draft_store.load_current_draft("demo", plan_ref)
    assert stale_approval.metadata["is_stale"] is True
    assert stale_draft.validation_state == DraftValidationState.STALE


def test_restore_rebases_existing_draft_with_optimistic_concurrency(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    revision_ids = iter(("rev_001", "rev_002"))
    revisions = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: next(revision_ids),
    )
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    first = revisions.create_generated_revision(
        "demo",
        ref,
        {"title": "First"},
    )
    second = revisions.create_generated_revision(
        "demo",
        ref,
        {"title": "Second"},
    )
    drafts = ArtifactDraftService(draft_store, revision_store)
    current = drafts.create_draft_from_revision(
        "demo",
        ref,
        first.revision_id,
        content={"title": "Manual edit"},
    )
    history = ArtifactHistoryService(
        revision_store,
        draft_store,
        drafts,
    )

    with pytest.raises(ArtifactConflictError, match="changed"):
        history.restore_revision_as_draft(
            "demo",
            ref,
            second.revision_id,
            expected_current_content_sha256="0" * 64,
        )

    restored = history.restore_revision_as_draft(
        "demo",
        ref,
        second.revision_id,
        expected_current_content_sha256=current.current_content_sha256,
    )

    assert restored.base_revision_id == second.revision_id
    assert restored.base_content_sha256 == second.content_sha256
    assert restored.current_content_sha256 == second.content_sha256
    assert restored.validation_state == DraftValidationState.UNCHECKED
