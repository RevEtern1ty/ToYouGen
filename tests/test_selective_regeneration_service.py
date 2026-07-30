import json

import core.production.content.assemble_script as assemble_script
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.text_generation import artifact_store


def test_regenerate_scene_script_creates_revision_without_mutating_draft(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    topic_dir = data_dir / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    artifact_store.save_selected_outline("demo", _outline())
    artifact_store.save_selected_scene_plan("demo", _scenes())
    ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001")
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    _approve(revision_store, draft_store, output_dir, ArtifactRef(ArtifactKind.OUTLINE), _outline())
    _approve(revision_store, draft_store, output_dir, ArtifactRef(ArtifactKind.SCENES), _scenes())
    base_revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_base",
    ).create_revision("demo", ref, {"id": "scene_001", "narration": "Base"})
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=base_revision.revision_id,
        base_sha256=base_revision.content_sha256,
        content={"id": "scene_001", "narration": "Manual draft"},
    )

    regenerated = SelectiveRegenerationService(
        output_dir,
        data_dir,
        revision_service=ArtifactRevisionService(
            revision_store,
            id_factory=lambda: "rev_regenerated",
        ),
    ).regenerate_scene_script("demo", "scene_001", mock=True)

    assert regenerated.revision_id == "rev_regenerated"
    assert regenerated.metadata["selective_regeneration"] is True
    assert regenerated.metadata["scene_id"] == "scene_001"
    assert regenerated.metadata["configuration_sha256"]
    assert draft_store.load_current_draft("demo", ref).content == {
        "id": "scene_001",
        "narration": "Manual draft",
    }
    assert [revision.revision_id for revision in revision_store.list_revisions("demo", ref)] == [
        "rev_base",
        "rev_regenerated",
    ]
    assert not (output_dir / "demo" / "text_generation" / "scene_scripts_selected.json").exists()


def test_regenerate_scene_creates_item_revision_without_mutating_scene_set(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    topic_dir = data_dir / "demo"
    topic_dir.mkdir(parents=True)
    (topic_dir / "config.yaml").write_text("", encoding="utf-8")
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    selected_scenes = _scenes()
    artifact_store.save_selected_outline("demo", _outline())
    artifact_store.save_selected_scene_plan("demo", selected_scenes)
    ref = ArtifactRef(ArtifactKind.SCENES)
    item_ref = ArtifactRef(ArtifactKind.SCENES, item_id="scene_001")
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    outline_revision = ArtifactRevisionService(revision_store).create_revision(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
        _outline(),
    )
    _approve_revision(
        revision_store,
        draft_store,
        output_dir,
        ArtifactRef(ArtifactKind.OUTLINE),
        outline_revision,
    )
    base_revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_scenes_base",
    ).create_revision("demo", ref, selected_scenes)
    _approve_revision(revision_store, draft_store, output_dir, ref, base_revision)
    manual_draft = _scenes()
    manual_draft["scenes"][0]["title"] = "Manual scene edit"
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=base_revision.revision_id,
        base_sha256=base_revision.content_sha256,
        content=manual_draft,
    )

    regenerated = SelectiveRegenerationService(
        output_dir,
        data_dir,
        revision_service=ArtifactRevisionService(
            revision_store,
            id_factory=lambda: "rev_scene_regenerated",
        ),
    ).regenerate_scene("demo", "scene_001", mock=True)

    assert regenerated.revision_id == "rev_scene_regenerated"
    assert regenerated.artifact_ref == item_ref
    assert regenerated.content["id"] == "scene_001"
    assert regenerated.content["section_id"] == "section_001"
    assert regenerated.content["order"] == 1
    assert regenerated.content["title"] == "Opening - regenerated"
    assert regenerated.metadata["selective_regeneration"] is True
    assert regenerated.metadata["scene_id"] == "scene_001"
    assert draft_store.load_current_draft("demo", ref).content == manual_draft
    assert artifact_store.load_selected_scene_plan("demo") == selected_scenes
    assert [revision.revision_id for revision in revision_store.list_revisions("demo", ref)] == [
        "rev_scenes_base",
    ]
    assert [revision.revision_id for revision in revision_store.list_revisions("demo", item_ref)] == [
        "rev_scene_regenerated",
    ]
    assert list(
        (output_dir / "demo" / "text_generation" / "scene_plan_candidates").glob(
            "scenes_*.json"
        )
    )


def test_integrating_regenerated_scene_creates_draft_and_preserves_other_scenes(
    tmp_path,
):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    (data_dir / "demo").mkdir(parents=True)
    (data_dir / "demo" / "config.yaml").write_text("", encoding="utf-8")
    revisions = RevisionStore(output_dir)
    drafts = DraftStore(output_dir)
    scenes = _scenes()
    scenes["scenes"].append(
        {
            **scenes["scenes"][0],
            "id": "scene_002",
            "order": 2,
            "title": "Untouched",
        }
    )
    base = ArtifactRevisionService(revisions).create_revision(
        "demo",
        ArtifactRef(ArtifactKind.SCENES),
        scenes,
    )
    _approve_revision(
        revisions,
        drafts,
        output_dir,
        ArtifactRef(ArtifactKind.SCENES),
        base,
    )
    item_ref = ArtifactRef(ArtifactKind.SCENES, item_id="scene_001")
    replacement = ArtifactRevisionService(revisions).create_revision(
        "demo",
        item_ref,
        {**scenes["scenes"][0], "title": "Regenerated"},
    )

    draft = SelectiveRegenerationService(
        output_dir,
        data_dir,
    ).integrate_scene_revision("demo", "scene_001", replacement.revision_id)

    assert draft.content["scenes"][0]["title"] == "Regenerated"
    assert draft.content["scenes"][1]["title"] == "Untouched"
    assert ApprovalStore(output_dir).load_approval(
        "demo",
        ArtifactRef(ArtifactKind.SCENES),
    ).approved_target_id == base.revision_id


def test_reassembly_creates_revision_without_overwriting_final_draft(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    data_dir = tmp_path / "data"
    (data_dir / "demo").mkdir(parents=True)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_dir)
    revisions = RevisionStore(output_dir)
    drafts = DraftStore(output_dir)
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    scenes_ref = ArtifactRef(ArtifactKind.SCENES)
    script_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001")
    final_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    for ref, content in (
        (outline_ref, _outline()),
        (scenes_ref, _scenes()),
        (
            script_ref,
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": "A complete approved narration for the opening scene.",
                "word_count": 8,
                "estimated_duration_sec": 60,
                "status": "written",
            },
        ),
    ):
        _approve(revisions, drafts, output_dir, ref, content)
    final = ArtifactRevisionService(revisions).create_revision(
        "demo",
        final_ref,
        "Original final script.",
    )
    ArtifactDraftService(drafts, revisions).save_current_draft(
        "demo",
        final_ref,
        base_revision_id=final.revision_id,
        base_sha256=final.content_sha256,
        content="Manual final draft must survive.",
    )

    SelectiveRegenerationService(output_dir, data_dir).reassemble_final_script(
        "demo"
    )

    assert drafts.load_current_draft("demo", final_ref).content == (
        "Manual final draft must survive."
    )
    assert len(revisions.list_revisions("demo", final_ref)) == 2


def test_downstream_plan_blocks_until_selected_revision_is_approved(tmp_path):
    service = SelectiveRegenerationService(
        tmp_path / "output",
        tmp_path / "data",
    )
    plan = service.build_downstream_plan(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
    )

    assert plan["current_state"] == "required_approval"
    assert {item["state"] for item in plan["affected_downstream"]} == {"blocked"}


def _approve(revision_store, draft_store, output_dir, ref, content):
    revision = ArtifactRevisionService(revision_store).create_revision(
        "demo",
        ref,
        content,
    )
    _approve_revision(revision_store, draft_store, output_dir, ref, revision)


def _approve_revision(revision_store, draft_store, output_dir, ref, revision):
    ApprovalService(
        ApprovalStore(output_dir),
        revision_store,
        draft_store,
    ).approve_revision("demo", ref, revision.revision_id)


def _outline():
    return {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "Opening",
                "purpose": "Open.",
                "key_points": ["Fact."],
                "estimated_duration_sec": 60,
            }
        ],
    }


def _scenes():
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "section_id": "section_001",
                "order": 1,
                "title": "Opening",
                "narration_goal": "Explain fact.",
                "narration": "",
                "duration_sec_estimate": 60,
                "visual_summary": "Opening visual.",
                "mood": "documentary",
                "image_count": 1,
                "fact_claim_ids": [],
                "status": "planned",
            }
        ],
    }
from core.application.artifacts.approval_service import ApprovalService
