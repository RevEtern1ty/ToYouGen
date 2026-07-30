import json

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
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
    assert regenerated.metadata == {
        "selective_regeneration": True,
        "scene_id": "scene_001",
    }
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
    base_revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_scenes_base",
    ).create_revision("demo", ref, selected_scenes)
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
    assert regenerated.metadata == {
        "selective_regeneration": True,
        "scene_id": "scene_001",
    }
    assert draft_store.load_current_draft("demo", ref).content == manual_draft
    assert artifact_store.load_selected_scene_plan("demo") == selected_scenes
    assert [revision.revision_id for revision in revision_store.list_revisions("demo", ref)] == [
        "rev_scenes_base",
    ]
    assert [revision.revision_id for revision in revision_store.list_revisions("demo", item_ref)] == [
        "rev_scene_regenerated",
    ]
    assert not list(
        (output_dir / "demo" / "text_generation" / "scene_plan_candidates").glob(
            "scenes_*.json"
        )
    )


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
