import json

import pytest

import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scenes as generate_scenes
import core.production.content.text_generation.artifact_store as artifact_store
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.pipeline.artifacts import OUTLINE_PATH, SCENES_PATH, SCENE_SCRIPTS_PATH
from core.pipeline.artifacts.validation import validate_artifact
from exceptions.validation import ValidationError


@pytest.mark.parametrize(
    ("key", "filename", "selected_name", "payload_factory"),
    [
        (OUTLINE_PATH, "outline.json", "outline_selected.json", lambda: _outline()),
        (SCENES_PATH, "scenes.json", "scenes_selected.json", lambda: _scenes()),
        (
            SCENE_SCRIPTS_PATH,
            "scene_scripts.json",
            "scene_scripts_selected.json",
            lambda: _scene_scripts(),
        ),
    ],
)
def test_top_level_artifact_must_match_selected_json(
    tmp_path,
    key,
    filename,
    selected_name,
    payload_factory,
):
    text_dir = tmp_path / "text_generation"
    text_dir.mkdir()
    _write_json(tmp_path / "outline.json", _outline())
    _write_json(tmp_path / "scenes.json", _scenes())
    payload = payload_factory()
    target = tmp_path / filename
    selected = text_dir / selected_name
    _write_json(target, payload)
    _write_json(selected, payload)

    validate_artifact(key, target)

    changed = json.loads(json.dumps(payload))
    if key == OUTLINE_PATH:
        changed["title"] = "Different selected title"
    else:
        changed["topic"] = "different_topic"
    _write_json(selected, changed)

    with pytest.raises(ValidationError, match="does not match selected"):
        validate_artifact(key, target)


def test_generate_scenes_reads_selected_outline(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    data_root = tmp_path / "data"
    topic_input = data_root / "demo"
    topic_input.mkdir(parents=True)
    (topic_input / "context.txt").write_text("Context.", encoding="utf-8")
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scenes, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_root)

    selected_outline = _outline()
    selected_outline["title"] = "Selected title"
    artifact_store.save_selected_outline("demo", selected_outline)
    revisions = RevisionStore(output_root)
    outline_revision = ArtifactRevisionService(revisions).create_revision(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
        selected_outline,
    )
    ApprovalService(
        ApprovalStore(output_root),
        revisions,
        DraftStore(output_root),
    ).approve_revision(
        "demo",
        ArtifactRef(ArtifactKind.OUTLINE),
        outline_revision.revision_id,
    )
    top_level_outline = _outline()
    top_level_outline["title"] = "Stale mirror title"
    outline_path = output_root / "demo" / "outline.json"
    _write_json(outline_path, top_level_outline)
    captured = {}

    class CapturingService:
        def __init__(self, **kwargs):
            pass

        def generate_scene_plan(self, **kwargs):
            captured["outline"] = kwargs["outline_json"]
            payload = _scenes()
            artifact_store.save_selected_scene_plan("demo", payload)
            return payload

    monkeypatch.setattr(
        generate_scenes,
        "StructuredTextGenerationService",
        CapturingService,
    )

    result = generate_scenes.run(
        "demo",
        {"outline_path": str(outline_path)},
        mock=True,
    )

    assert captured["outline"]["title"] == "Selected title"
    assert captured["outline"]["title"] != "Stale mirror title"
    assert result["scenes_path"] == str(
        output_root / "demo" / "text_generation" / "scenes_selected.json"
    )


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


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
                "purpose": "Introduce the topic.",
                "key_points": ["Context."],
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
                "narration_goal": "Introduce the topic.",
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


def _scene_scripts():
    narration = "A complete and stable narration for the opening scene."
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": narration,
                "word_count": len(narration.split()),
                "estimated_duration_sec": 60,
                "status": "written",
            }
        ],
    }
