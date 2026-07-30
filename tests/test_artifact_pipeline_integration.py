import json

import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scenes as generate_scenes
import core.production.content.text_generation.artifact_store as artifact_store
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.resolution_service import ArtifactResolutionService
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
    assert draft_service.get_current_draft("demo", ref) == draft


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


def _patch_text_roots(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_dir)
    monkeypatch.setattr(generate_scenes, "OUTPUT_DIR", output_dir)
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
