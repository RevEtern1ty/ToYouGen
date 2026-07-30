import core.production.content.generate_outline as generate_outline
import core.production.content.generate_scene_scripts as generate_scene_scripts
import core.production.content.generate_scenes as generate_scenes
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content import assemble_script
from core.production.content.text_generation import artifact_store


def test_generate_outline_records_unapproved_generated_revision(
    tmp_path,
    monkeypatch,
):
    output_root = tmp_path / "output"
    data_root = tmp_path / "data"
    monkeypatch.setenv("TOYOUGEN_JOB_ID", "job-test-outline")
    _write_topic_context(data_root, "demo")
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_outline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_outline, "DATA_DIR", data_root)

    class OutlineService:
        def __init__(self, **kwargs):
            pass

        def generate_outline(self, **kwargs):
            artifact_store.save_selected_outline("demo", _outline())

    monkeypatch.setattr(generate_outline, "StructuredTextGenerationService", OutlineService)

    generate_outline.run("demo", mock=True)

    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revisions = RevisionStore(output_root).list_revisions("demo", ref)
    assert len(revisions) == 1
    assert revisions[0].source == RevisionSource.GENERATED
    assert revisions[0].content == _outline()
    assert revisions[0].generation_run_id == "job-test-outline"
    assert not ApprovalStore(output_root).approval_path("demo", ref).exists()


def test_generate_scene_scripts_records_per_scene_revisions(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(generate_scene_scripts, "OUTPUT_DIR", output_root)
    artifact_store.save_selected_outline("demo", _outline())
    artifact_store.save_selected_scene_plan("demo", _scenes())
    _approve(output_root, ArtifactRef(ArtifactKind.OUTLINE), _outline())
    _approve(output_root, ArtifactRef(ArtifactKind.SCENES), _scenes())

    class SceneScriptService:
        def __init__(self, **kwargs):
            pass

        def generate_scene_scripts(self, **kwargs):
            artifact_store.save_selected_scene_scripts("demo", _scene_scripts())

    monkeypatch.setattr(
        generate_scene_scripts,
        "StructuredTextGenerationService",
        SceneScriptService,
    )

    generate_scene_scripts.run(
        "demo",
        {"outline_path": "outline.json", "scenes_path": "scenes.json"},
        mock=True,
    )

    ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001")
    revisions = RevisionStore(output_root).list_revisions("demo", ref)
    assert len(revisions) == 1
    assert revisions[0].content["narration"] == "Opening narration."


def test_assemble_script_records_final_script_revision(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_root)
    artifact_store.save_selected_outline("demo", _outline())
    artifact_store.save_selected_scene_scripts("demo", _scene_scripts())
    _approve(output_root, ArtifactRef(ArtifactKind.OUTLINE), _outline())
    _approve(output_root, ArtifactRef(ArtifactKind.SCENES), _scenes())
    _approve(
        output_root,
        ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_001"),
        _scene_scripts()["scenes"][0],
    )

    result = assemble_script.run("demo", {"scene_scripts_path": "scene_scripts.json"})

    ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    revisions = RevisionStore(output_root).list_revisions("demo", ref)
    assert result["script_path"] == str(
        output_root / "demo" / "text_generation" / "final_script_generated.txt"
    )
    assert len(revisions) == 1
    assert revisions[0].content.startswith("Title: Demo")


def _write_topic_context(data_root, topic):
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "context.txt").write_text("Context.", encoding="utf-8")


def _approve(output_root, ref, content):
    revisions = RevisionStore(output_root)
    revision = ArtifactRevisionService(revisions).create_revision("demo", ref, content)
    ApprovalService(
        ApprovalStore(output_root),
        revisions,
        DraftStore(output_root),
    ).approve_revision("demo", ref, revision.revision_id)


def _outline():
    return {
        "topic": "demo",
        "title": "Demo",
        "language": "en",
        "target_duration_sec": 60,
        "style": "documentary",
        "sections": [],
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
                "narration_goal": "Open.",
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
    return {
        "topic": "demo",
        "scenes": [
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": "Opening narration.",
                "word_count": 2,
                "estimated_duration_sec": 60,
                "status": "written",
            }
        ],
    }
