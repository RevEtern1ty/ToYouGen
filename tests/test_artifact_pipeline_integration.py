"""Verify that pipeline runs populate the versioned artifact store."""

import json

import core.production.content.assemble_script as assemble_script
import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scenes as generate_scenes
import core.production.content.text_generation.artifact_store as artifact_store
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.draft import DraftValidationState
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore


def test_regeneration_creates_revision_and_preserves_manual_draft(
    tmp_path,
    monkeypatch,
):
    output_dir, _ = _patch_text_roots(tmp_path, monkeypatch)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    first = generate_outline.run("demo", mock=True)
    revision_store = RevisionStore(output_dir)
    draft_service = ArtifactDraftService(
        DraftStore(output_dir),
        revision_store,
    )
    draft = draft_service.create_draft_from_revision(
        "demo",
        ref,
        first["outline_revision_id"],
        content={"title": "Manual draft"},
    )

    second = generate_outline.run("demo", mock=True)

    revisions = revision_store.list_revisions("demo", ref)
    assert len(revisions) == 2
    assert first["outline_revision_id"] != second["outline_revision_id"]
    current = draft_service.get_current_draft("demo", ref)
    assert current.draft_id == draft.draft_id
    assert current.base_revision_id == draft.base_revision_id
    assert current.content == draft.content
    assert current.current_content_sha256 == draft.current_content_sha256
    assert current.validation_state == DraftValidationState.STALE
    assert current.metadata["stale_reason"] == "active_revision_changed"
    assert draft_service.is_draft_stale("demo", ref) is True


def test_approved_revision_remains_selected_after_regeneration(
    tmp_path,
    monkeypatch,
):
    output_dir, _ = _patch_text_roots(tmp_path, monkeypatch)
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    generated = generate_outline.run("demo", mock=True)
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    draft_service = ArtifactDraftService(draft_store, revision_store)
    approved_content = _approved_outline()
    draft_service.create_draft_from_revision(
        "demo",
        ref,
        generated["outline_revision_id"],
        content=approved_content,
    )
    approval = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_draft("demo", ref)

    generate_outline.run("demo", mock=True)

    assert json.loads(
        (output_dir / "demo" / "outline.json").read_text(encoding="utf-8")
    ) == approved_content
    assert artifact_store.load_selected_outline("demo") == approved_content
    assert (
        approval_store.load_approval("demo", ref).approved_revision_id
        == approval.approved_revision_id
    )
    assert draft_service.is_draft_stale("demo", ref) is False


def test_downstream_generation_consumes_approved_outline(
    tmp_path,
    monkeypatch,
):
    output_dir, _ = _patch_text_roots(tmp_path, monkeypatch)
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    generated = generate_outline.run("demo", mock=True)
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    drafts = ArtifactDraftService(draft_store, revision_store)
    drafts.create_draft_from_revision(
        "demo",
        outline_ref,
        generated["outline_revision_id"],
        content=_approved_outline(),
    )
    ApprovalService(
        ApprovalStore(output_dir),
        revision_store,
        draft_store,
    ).approve_draft("demo", outline_ref)
    captured = {}

    class CapturingService:
        def __init__(self, **kwargs):
            pass

        def generate_scene_plan(self, **kwargs):
            captured["outline"] = kwargs["outline_json"]
            document = {"topic": "demo", "scenes": []}
            artifact_store.save_selected_scene_plan("demo", document)
            return document

    monkeypatch.setattr(
        generate_scenes,
        "StructuredTextGenerationService",
        CapturingService,
    )
    generate_scenes.run(
        "demo",
        {"outline_path": str(output_dir / "demo" / "outline.json")},
        mock=True,
    )

    assert captured["outline"]["title"] == "Approved title"


def test_resolution_reads_legacy_selected_artifact(tmp_path):
    output_dir = tmp_path / "output"
    selected = output_dir / "demo" / "text_generation" / "outline_selected.json"
    selected.parent.mkdir(parents=True)
    selected.write_text(json.dumps(_approved_outline()), encoding="utf-8")

    resolved = ArtifactResolutionService(output_dir).resolve(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
    )

    assert resolved.legacy_fallback is True
    assert resolved.content["title"] == "Approved title"


def test_assembly_consumes_approved_scene_script_and_preserves_approved_final(
    tmp_path,
    monkeypatch,
):
    output_dir, _ = _patch_text_roots(tmp_path, monkeypatch)
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    draft_store = DraftStore(output_dir)
    revisions = ArtifactRevisionService(revision_store)
    approvals = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    )
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    script_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_001")
    final_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    outline = revisions.create_generated_revision(
        "demo",
        outline_ref,
        _approved_outline(),
    )
    first_script = revisions.create_generated_revision(
        "demo",
        script_ref,
        _scene_script("Approved narration."),
    )
    second_script = revisions.create_generated_revision(
        "demo",
        script_ref,
        _scene_script("New unapproved narration."),
    )
    approvals.approve_revision("demo", outline_ref, outline.revision_id)
    approvals.approve_revision("demo", script_ref, first_script.revision_id)
    selected_path = artifact_store.save_selected_scene_scripts(
        "demo",
        {
            "topic": "demo",
            "scenes": [second_script.content],
        },
    )

    first_result = assemble_script.run(
        "demo",
        {"scene_scripts_path": str(selected_path)},
        mock=True,
    )
    first_content = (output_dir / "demo" / "script.txt").read_text(
        encoding="utf-8"
    )
    approvals.approve_revision(
        "demo",
        final_ref,
        first_result["final_script_revision_id"],
    )
    approvals.approve_revision("demo", script_ref, second_script.revision_id)

    second_result = assemble_script.run(
        "demo",
        {"scene_scripts_path": str(selected_path)},
        mock=True,
    )

    assert "Approved narration." in first_content
    assert "New unapproved narration." not in first_content
    assert (
        second_result["final_script_revision_id"]
        != first_result["final_script_revision_id"]
    )
    generated_second = revision_store.load_revision(
        "demo",
        final_ref,
        second_result["final_script_revision_id"],
    )
    assert "New unapproved narration." in generated_second.content
    assert (
        output_dir / "demo" / "script.txt"
    ).read_text(encoding="utf-8") == first_content
    assert (
        approval_store.load_approval("demo", final_ref).approved_revision_id
        == first_result["final_script_revision_id"]
    )


def _patch_text_roots(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_dir)
    monkeypatch.setattr(generate_scenes, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_dir)
    return output_dir, data_dir


def _approved_outline():
    return {
        "topic": "demo",
        "title": "Approved title",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [],
    }


def _scene_script(narration):
    return {
        "id": "scene_001",
        "title": "Opening",
        "narration": narration,
        "word_count": len(narration.split()),
        "estimated_duration_sec": 60,
        "status": "written",
    }
