import pytest

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.artifacts.scene_plan_service import (
    SCENES_REF,
    ScenePlanService,
    reorder_scene_content,
)
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError


def test_scene_plan_service_reorders_scenes_as_draft(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_scenes",
    ).create_revision("demo", SCENES_REF, _scenes())

    draft = ScenePlanService(output_dir, revision_store, draft_store).reorder_scenes(
        "demo",
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        scene_ids=["scene_002", "scene_001"],
    )

    assert [scene["id"] for scene in draft.content["scenes"]] == [
        "scene_002",
        "scene_001",
    ]
    assert [scene["order"] for scene in draft.content["scenes"]] == [1, 2]
    assert revision_store.load_revision(
        "demo",
        SCENES_REF,
        revision.revision_id,
    ).content["scenes"][0]["id"] == "scene_001"


def test_scene_plan_service_reorders_existing_draft_without_losing_edits(tmp_path):
    output_dir = tmp_path / "output"
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_scenes",
    ).create_revision("demo", SCENES_REF, _scenes())
    edited = _scenes()
    edited["scenes"][1]["title"] = "Edited Second"
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        SCENES_REF,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content=edited,
    )

    draft = ScenePlanService(output_dir, revision_store, draft_store).reorder_scenes(
        "demo",
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        scene_ids=["scene_002", "scene_001"],
    )

    assert draft.content["scenes"][0]["title"] == "Edited Second"


def test_reorder_scene_content_rejects_missing_scene_ids():
    with pytest.raises(ValidationError, match="scene_ids must match"):
        reorder_scene_content(_scenes(), ["scene_002"])


def _scenes():
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "section_id": "section_001",
                "order": 1,
                "title": "Opening",
                "narration_goal": "Open.",
                "narration": "",
                "duration_sec_estimate": 30,
                "visual_summary": "Opening visual.",
                "mood": "calm",
                "image_count": 1,
                "fact_claim_ids": [],
                "status": "planned",
            },
            {
                "id": "scene_002",
                "section_id": "section_001",
                "order": 2,
                "title": "Second",
                "narration_goal": "Continue.",
                "narration": "",
                "duration_sec_estimate": 30,
                "visual_summary": "Second visual.",
                "mood": "focused",
                "image_count": 1,
                "fact_claim_ids": [],
                "status": "planned",
            },
        ],
    }
