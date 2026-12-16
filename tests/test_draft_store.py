"""Exercise draft persistence and concurrent edit protection."""

from datetime import datetime, timezone

import pytest

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.draft import DRAFT_CURRENT_ID
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_draft_service_saves_current_draft_against_matching_base_hash(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    service = ArtifactDraftService(
        draft_store,
        revision_store,
        clock=lambda: datetime(2026, 7, 1, 13, 0, tzinfo=timezone.utc),
    )

    draft = service.save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content={"title": "Manual edit"},
        editor_state={"cursor": 4},
    )

    assert draft.draft_id == DRAFT_CURRENT_ID
    assert draft.is_stale is False
    assert draft_store.load_current_draft("demo", ref).content == {"title": "Manual edit"}
    assert (
        output_dir
        / "demo"
        / "text_factory"
        / "artifacts"
        / "outline"
        / "drafts"
        / "current.json"
    ).is_file()


def test_draft_service_rejects_stale_base_hash_without_writing_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    service = ArtifactDraftService(draft_store, revision_store)

    with pytest.raises(ValidationError, match="Draft base hash"):
        service.save_current_draft(
            "demo",
            ref,
            base_revision_id=revision.revision_id,
            base_sha256="not-the-current-hash",
            content={"title": "Manual edit"},
        )

    assert not draft_store.current_draft_path("demo", ref).exists()
