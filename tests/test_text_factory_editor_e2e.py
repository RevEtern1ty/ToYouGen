import hashlib
import json
from types import SimpleNamespace

import core.service.topic_workspace_service as workspace_module
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.compare_service import ArtifactCompareService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.export_service import ExportService
from core.application.artifacts.restore_service import ArtifactRestoreService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.artifacts.scene_plan_service import ScenePlanService
from core.application.prompts.prompt_render_service import PromptRenderService
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.provenance_store import ProvenanceStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.service.quality_report_service import QualityReportService
from core.service.topic_workspace_service import TopicWorkspaceService


def test_editable_text_factory_authoring_flow_acceptance(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(
        workspace_module,
        "list_topics",
        lambda: {"demo": SimpleNamespace(status="approved")},
    )
    revision_store = RevisionStore(output_dir)
    draft_store = DraftStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    prompt_store = PromptTemplateStore(output_dir)
    provenance_store = ProvenanceStore(output_dir)

    prompt = PromptTemplateService(
        prompt_store,
        id_factory=lambda: "prompt_outline_001",
    ).save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="You are writing about {{ topic }}.",
        user_template="Return outline for {{ topic }} using {{ tone }} tone.",
    )
    rendered = PromptRenderService(prompt_store).render(
        "demo",
        PromptStage.OUTLINE,
        {"topic": "Demo Topic", "tone": "plain"},
    )
    assert prompt.revision_id == "prompt_outline_001"
    assert "Demo Topic" in rendered.combined_text

    scenes_ref = ArtifactRef(ArtifactKind.SCENES)
    scenes_revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_scenes_001",
    ).create_revision("demo", scenes_ref, _scenes())
    scenes_draft = ScenePlanService(
        output_dir,
        revision_store,
        draft_store,
    ).reorder_scenes(
        "demo",
        base_revision_id=scenes_revision.revision_id,
        base_sha256=scenes_revision.content_sha256,
        scene_ids=["scene_002", "scene_001"],
    )
    scenes_approval = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_current_draft("demo", scenes_ref)

    final_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    ids = iter(["rev_final_001", "rev_final_002"])
    revision_service = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: next(ids),
    )
    base = revision_service.create_revision(
        "demo",
        final_ref,
        "Base final script with enough text.",
    )
    draft = ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        final_ref,
        base_revision_id=base.revision_id,
        base_sha256=base.content_sha256,
        content="Manual final script with enough text.",
    )
    approval = ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_current_draft("demo", final_ref)
    regenerated = revision_service.create_revision(
        "demo",
        final_ref,
        "Regenerated final script with enough text.",
    )

    compare = ArtifactCompareService(revision_store).compare_revisions(
        "demo",
        final_ref,
        base.revision_id,
        regenerated.revision_id,
    )
    restored, restored_approval = ArtifactRestoreService(
        revision_store,
        approval_store,
        draft_store,
    ).restore_revision(
        "demo",
        final_ref,
        base.revision_id,
        approve=True,
    )
    script_hash = _text_sha256(restored.content)
    _write_json(
        output_dir / "demo" / "script_validation.json",
        {"valid": True, "script_sha256": script_hash},
    )
    _write_json(
        output_dir / "demo" / "script_fact_report.json",
        {"status": "passed", "script_sha256": script_hash},
    )
    quality = QualityReportService(
        output_dir,
        revision_store=revision_store,
        draft_store=draft_store,
        approval_store=approval_store,
    ).load_quality_report("demo", target="approved")
    export = ExportService(
        output_dir,
        revision_store=revision_store,
        draft_store=draft_store,
        approval_store=approval_store,
    ).export_final_script("demo", export_format="txt")
    workspace = TopicWorkspaceService(
        output_dir,
        revision_store,
        draft_store,
        approval_store,
        prompt_store,
    ).load_workspace("demo").to_dict()

    assert draft.content == "Manual final script with enough text."
    assert approval.approved_target_kind == ApprovalTargetKind.REVISION
    assert compare.changed is True
    assert restored.source.value == "restored"
    assert restored_approval.approved_target_id == restored.revision_id
    assert quality["validation"]["binding"]["is_current_for_target"] is True
    assert quality["fact_check"]["binding"]["is_current_for_target"] is True
    assert export.target_id == restored.revision_id
    assert [scene["id"] for scene in scenes_draft.content["scenes"]] == [
        "scene_002",
        "scene_001",
    ]
    assert scenes_approval.approved_target_kind == ApprovalTargetKind.REVISION
    assert "Base final script" in (output_dir / "demo" / "exports" / f"final_script_revision_{restored.revision_id}.txt").read_text(
        encoding="utf-8"
    )
    scenes_summary = _artifact(workspace, "scenes")
    assert scenes_summary["approval"]["approved_target_kind"] == "revision"
    final_summary = _artifact(workspace, "final_script")
    assert final_summary["revision_count"] == 4
    assert final_summary["approval"]["approved_target_id"] == restored.revision_id
    provenance_types = [
        event.event_type for event in provenance_store.list_events("demo")
    ]
    assert "artifact_draft_saved" in provenance_types
    assert "artifact_restored" in provenance_types
    assert "artifact_exported" in provenance_types


def _artifact(data, kind, item_id=None):
    for artifact in data["artifacts"]:
        ref = artifact["artifact_ref"]
        if ref["kind"] == kind and ref["item_id"] == item_id:
            return artifact
    raise AssertionError(f"artifact not found: {kind}/{item_id}")


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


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
