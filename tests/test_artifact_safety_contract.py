"""Check artifact paths and reject operations outside a project."""

import json

import pytest

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.errors import (
    ArtifactConflictError,
    ArtifactIntegrityError,
    UnsupportedArtifactSchemaError,
)
from core.domain.artifacts.draft import DraftValidationState
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_draft_save_rejects_stale_content_hash(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    service = ArtifactDraftService(draft_store, revision_store)
    original = service.create_draft_from_revision(
        "demo",
        ref,
        revision.revision_id,
    )
    updated = service.save_draft(
        "demo",
        ref,
        {"title": "First edit"},
        expected_current_content_sha256=original.current_content_sha256,
    )

    with pytest.raises(ArtifactConflictError, match="changed"):
        service.save_draft(
            "demo",
            ref,
            {"title": "Stale edit"},
            expected_current_content_sha256=original.current_content_sha256,
        )

    assert service.get_current_draft("demo", ref) == updated


def test_draft_save_preserves_stale_state_and_editor_metadata(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    service = ArtifactDraftService(draft_store, revision_store)
    original = service.create_draft_from_revision(
        "demo",
        ref,
        revision.revision_id,
        metadata={"editor_state": {"cursor": 9}},
    )
    stale = service.mark_stale(
        "demo",
        ref,
        reason="upstream_changed",
        upstream=ref,
        upstream_revision_id="rev_002",
    )

    saved = service.save_draft(
        "demo",
        ref,
        {"title": "Edit while stale"},
        expected_current_content_sha256=stale.current_content_sha256,
        metadata={"selection": [0, 4]},
    )

    assert saved.validation_state == DraftValidationState.STALE
    assert saved.metadata["editor_state"] == {"cursor": 9}
    assert saved.metadata["selection"] == [0, 4]
    assert saved.metadata["stale_reason"] == "upstream_changed"

    with pytest.raises(ValidationError, match="only be cleared by rebasing"):
        service.save_draft(
            "demo",
            ref,
            {"title": "Unsafe clear"},
            expected_current_content_sha256=saved.current_content_sha256,
            validation_state=DraftValidationState.VALID,
        )
    assert original.draft_id == saved.draft_id


def test_failed_draft_write_preserves_current_record_and_removes_lock(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    service = ArtifactDraftService(draft_store, revision_store)
    original = service.create_draft_from_revision(
        "demo",
        ref,
        revision.revision_id,
    )

    def fail_write(path, payload):
        raise OSError("simulated draft write failure")

    monkeypatch.setattr(
        "core.infrastructure.storage.draft_store.atomic_write_json",
        fail_write,
    )
    with pytest.raises(OSError, match="simulated draft"):
        service.save_draft(
            "demo",
            ref,
            {"title": "Lost edit"},
            expected_current_content_sha256=original.current_content_sha256,
        )

    assert draft_store.load_current_draft("demo", ref) == original
    assert not (
        draft_store.current_draft_path("demo", ref).parent / ".current.lock"
    ).exists()


def test_revision_store_rejects_duplicate_revision_without_overwrite(tmp_path):
    store = RevisionStore(tmp_path / "output")
    service = ArtifactRevisionService(store, id_factory=lambda: "rev_same")
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    first = service.create_generated_revision("demo", ref, {"title": "First"})

    with pytest.raises(FileExistsError, match="already exists"):
        service.create_generated_revision("demo", ref, {"title": "Second"})

    assert store.load_revision("demo", ref, first.revision_id).content == {
        "title": "First"
    }


def test_draft_creation_rejects_missing_base_revision(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    service = ArtifactDraftService(
        DraftStore(output_dir),
        RevisionStore(output_dir),
    )

    with pytest.raises(ValidationError, match="not found"):
        service.create_draft_from_revision(
            "demo",
            ref,
            "rev_missing",
        )


def test_revision_store_rejects_corrupt_json(tmp_path):
    store, ref, revision = _stored_revision(tmp_path)
    path = store.revision_path("demo", ref, revision.revision_id)
    path.write_text("{invalid", encoding="utf-8")

    with pytest.raises(ValidationError, match="Invalid JSON artifact"):
        store.load_revision("demo", ref, revision.revision_id)


def test_revision_store_rejects_unsupported_schema_version(tmp_path):
    store, ref, revision = _stored_revision(tmp_path)
    path = store.revision_path("demo", ref, revision.revision_id)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 999
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(UnsupportedArtifactSchemaError, match="unsupported"):
        store.load_revision("demo", ref, revision.revision_id)


def test_revision_store_rejects_content_hash_mismatch(tmp_path):
    store, ref, revision = _stored_revision(tmp_path)
    path = store.revision_path("demo", ref, revision.revision_id)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["content"]["title"] = "Tampered"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ArtifactIntegrityError, match="hash"):
        store.load_revision("demo", ref, revision.revision_id)


def test_draft_store_rejects_unsupported_schema_version(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    ArtifactDraftService(draft_store, revision_store).create_draft_from_revision(
        "demo",
        ref,
        revision.revision_id,
    )
    path = draft_store.current_draft_path("demo", ref)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 999
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(UnsupportedArtifactSchemaError, match="unsupported"):
        draft_store.load_current_draft("demo", ref)


def test_approval_store_rejects_corrupt_json(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_revision("demo", ref, revision.revision_id)
    approval_store.approval_path("demo", ref).write_text(
        "{invalid",
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="Invalid JSON artifact"):
        approval_store.load_approval("demo", ref)


def test_approved_artifact_rejects_pointer_hash_mismatch(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    draft_store = DraftStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    service = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    )
    service.approve_revision("demo", ref, revision.revision_id)
    path = approval_store.approval_path("demo", ref)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["approved_content_sha256"] = "0" * 64
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValidationError, match="does not match"):
        service.get_approved_artifact("demo", ref)


def test_content_hash_rejects_non_standard_json_numbers():
    from core.domain.artifacts.revision import calculate_content_sha256

    with pytest.raises(ArtifactIntegrityError, match="JSON serializable"):
        calculate_content_sha256({"value": float("nan")})


def test_revision_listing_rejects_incomplete_revision_directory(tmp_path):
    output_dir = tmp_path / "output"
    store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    incomplete = store.revisions_root("demo", ref) / "rev_incomplete"
    incomplete.mkdir(parents=True)

    with pytest.raises(ArtifactIntegrityError, match="missing revision.json"):
        store.list_revisions("demo", ref)


def test_failed_revision_write_leaves_no_partial_record(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)

    def fail_write(path, payload):
        raise OSError("simulated write failure")

    monkeypatch.setattr(
        "core.infrastructure.storage.revision_store.atomic_write_json",
        fail_write,
    )
    with pytest.raises(OSError, match="simulated"):
        ArtifactRevisionService(
            store,
            id_factory=lambda: "rev_failed",
        ).create_generated_revision("demo", ref, {"title": "Generated"})

    assert not store.revision_path("demo", ref, "rev_failed").parent.exists()


def test_approval_rejects_missing_revision(tmp_path):
    output_dir = tmp_path / "output"
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    service = ApprovalService(
        ApprovalStore(output_dir),
        RevisionStore(output_dir),
        DraftStore(output_dir),
    )

    with pytest.raises(ValidationError, match="not found"):
        service.approve_revision("demo", ref, "rev_missing")


@pytest.mark.parametrize("item_id", ["../scene", "scene/one", "scene one"])
def test_artifact_ref_rejects_unsafe_item_ids(item_id):
    with pytest.raises(ValueError, match="storage-safe"):
        ArtifactRef(ArtifactKind.SCENE, item_id)


@pytest.mark.parametrize("topic", ["../demo", "demo/topic", "demo topic"])
def test_generation_rejects_unsafe_topic_before_writing(tmp_path, monkeypatch, topic):
    import core.production.content.generate_outline as generate_outline

    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(generate_outline, "DATA_DIR", tmp_path / "data")

    with pytest.raises(ValidationError, match="Invalid topic name"):
        generate_outline.run(topic, mock=True)

    assert not (tmp_path / "output").exists()


def test_revision_store_applies_root_containment_to_nested_paths(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    store = RevisionStore(output_dir)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    checked_paths = []

    def reject_nested_path(path, root):
        checked_paths.append(path)
        raise ValidationError(f"Refusing path outside allowed root: {path}")

    monkeypatch.setattr(
        "core.infrastructure.storage.artifact_paths.ensure_within_root",
        reject_nested_path,
    )

    with pytest.raises(ValidationError, match="outside allowed root"):
        ArtifactRevisionService(
            store,
            id_factory=lambda: "rev_escape",
        ).create_generated_revision("demo", ref, {"title": "Generated"})
    assert checked_paths
    assert checked_paths[0].name == "revisions"


def _stored_revision(tmp_path):
    store = RevisionStore(tmp_path / "output")
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        store,
        id_factory=lambda: "rev_001",
    ).create_generated_revision("demo", ref, {"title": "Generated"})
    return store, ref, revision
