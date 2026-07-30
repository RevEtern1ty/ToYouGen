import json

import pytest

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.materialization_service import (
    ArtifactMaterializationService,
)
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_resolution_prefers_approved_revision_over_newer_generated_revision(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revisions = RevisionStore(output_dir)
    revision_service = ArtifactRevisionService(revisions)
    approved = revision_service.create_revision("demo", ref, {"title": "Approved"})
    ApprovalService(
        ApprovalStore(output_dir),
        revisions,
        DraftStore(output_dir),
    ).approve_revision("demo", ref, approved.revision_id)
    revision_service.create_revision("demo", ref, {"title": "New candidate"})

    resolved = ArtifactResolutionService(output_dir).resolve("demo", ref)

    assert resolved.approved is True
    assert resolved.target_id == approved.revision_id
    assert resolved.content == {"title": "Approved"}


def test_resolution_requires_explicit_approval_for_downstream_input(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    ArtifactRevisionService(RevisionStore(output_dir)).create_revision(
        "demo",
        ref,
        {"title": "Candidate"},
    )

    with pytest.raises(ValidationError, match="must be approved"):
        ArtifactResolutionService(output_dir).resolve(
            "demo",
            ref,
            require_approval=True,
        )


def test_approving_draft_snapshots_immutable_revision(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revisions = RevisionStore(output_dir)
    drafts = DraftStore(output_dir)
    base = ArtifactRevisionService(revisions).create_revision(
        "demo",
        ref,
        {"title": "Base"},
    )
    ArtifactDraftService(drafts, revisions).save_current_draft(
        "demo",
        ref,
        base_revision_id=base.revision_id,
        base_sha256=base.content_sha256,
        content={"title": "Approved edit"},
    )

    approval = ApprovalService(
        ApprovalStore(output_dir),
        revisions,
        drafts,
    ).approve_current_draft("demo", ref)

    assert approval.approved_target_kind.value == "revision"
    approved = revisions.load_revision("demo", ref, approval.approved_target_id)
    assert approved.content == {"title": "Approved edit"}


def test_legacy_is_only_used_when_no_revision_exists(tmp_path):
    output_dir = tmp_path / "output"
    topic_root = output_dir / "demo"
    topic_root.mkdir(parents=True)
    (topic_root / "outline.json").write_text(
        json.dumps({"title": "Legacy"}),
        encoding="utf-8",
    )
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    resolver = ArtifactResolutionService(output_dir)

    assert resolver.resolve("demo", ref).legacy_fallback is True

    ArtifactRevisionService(RevisionStore(output_dir)).create_revision(
        "demo",
        ref,
        {"title": "Revision"},
    )
    resolved = resolver.resolve("demo", ref)
    assert resolved.legacy_fallback is False
    assert resolved.content == {"title": "Revision"}


def test_materialization_is_explicit_and_uses_approved_revision(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revisions = RevisionStore(output_dir)
    revision = ArtifactRevisionService(revisions).create_revision(
        "demo",
        ref,
        "Approved final script.",
    )
    ApprovalService(
        ApprovalStore(output_dir),
        revisions,
        DraftStore(output_dir),
    ).approve_revision("demo", ref, revision.revision_id)

    result = ArtifactMaterializationService(output_dir).materialize("demo", ref)

    assert result.revision_id == revision.revision_id
    assert (output_dir / "demo" / "script.txt").read_text(
        encoding="utf-8"
    ) == "Approved final script.\n"
