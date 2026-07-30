from types import SimpleNamespace

import core.service.topic_workspace_service as workspace_module
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.service.topic_workspace_service import TopicWorkspaceService


def test_topic_workspace_service_collects_artifacts_prompts_and_approvals(
    tmp_path,
    monkeypatch,
):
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
    ref = ArtifactRef(ArtifactKind.OUTLINE)
    revision = ArtifactRevisionService(
        revision_store,
        id_factory=lambda: "rev_001",
    ).create_revision("demo", ref, {"title": "Generated"})
    ArtifactDraftService(draft_store, revision_store).save_current_draft(
        "demo",
        ref,
        base_revision_id=revision.revision_id,
        base_sha256=revision.content_sha256,
        content={"title": "Manual"},
    )
    ApprovalService(
        approval_store,
        revision_store,
        draft_store,
    ).approve_current_draft("demo", ref)
    PromptTemplateService(
        prompt_store,
        id_factory=lambda: "pr_001",
    ).save_template(
        "demo",
        PromptStage.OUTLINE,
        system_template="System",
        user_template="User",
    )

    workspace = TopicWorkspaceService(
        output_dir,
        revision_store,
        draft_store,
        approval_store,
        prompt_store,
    ).load_workspace("demo")
    data = workspace.to_dict()

    outline = _artifact(data, "outline")
    prompt = _prompt(data, "outline")
    assert data["status"] == "approved"
    assert outline["revision_count"] == 2
    assert outline["current_revision_id"] != "rev_001"
    assert outline["current_draft"]["content"] == {"title": "Manual"}
    assert (
        outline["approval"]["approved_target_kind"]
        == ApprovalTargetKind.REVISION.value
    )
    assert outline["is_stale"] is False
    assert prompt == {
        "stage": "outline",
        "revision_count": 1,
        "current_revision_id": "pr_001",
    }


def test_topic_workspace_service_discovers_scene_script_items(tmp_path, monkeypatch):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(
        workspace_module,
        "list_topics",
        lambda: {"demo": SimpleNamespace(status="done")},
    )
    scene_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id="scene_004")
    ArtifactRevisionService(
        RevisionStore(output_dir),
        id_factory=lambda: "rev_scene_004",
    ).create_revision("demo", scene_ref, {"narration": "Scene text"})

    data = TopicWorkspaceService(output_dir).load_workspace("demo").to_dict()

    scene = _artifact(data, "scene_script", "scene_004")
    assert scene["revision_count"] == 1
    assert scene["current_revision_id"] == "rev_scene_004"


def test_workspace_marks_downstream_approval_stale_after_upstream_approval(
    tmp_path,
    monkeypatch,
):
    output_dir = tmp_path / "output"
    monkeypatch.setattr(
        workspace_module,
        "list_topics",
        lambda: {"demo": SimpleNamespace(status="approved")},
    )
    revision_store = RevisionStore(output_dir)
    approval_store = ApprovalStore(output_dir)
    service = ArtifactRevisionService(
        revision_store,
        id_factory=_ids("rev_outline", "rev_scenes"),
    )
    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    scenes_ref = ArtifactRef(ArtifactKind.SCENES)
    outline = service.create_revision("demo", outline_ref, {"title": "Outline"})
    scenes = service.create_revision("demo", scenes_ref, {"scenes": []})
    approval_service = ApprovalService(
        approval_store,
        revision_store,
        DraftStore(output_dir),
    )
    approval_service.approve_revision("demo", scenes_ref, scenes.revision_id)

    approval_service.approve_revision("demo", outline_ref, outline.revision_id)

    workspace = TopicWorkspaceService(
        output_dir,
        revision_store=revision_store,
        approval_store=approval_store,
    ).load_workspace("demo").to_dict()
    stale_scenes = _artifact(workspace, "scenes")
    assert stale_scenes["is_stale"] is True
    assert stale_scenes["approval"]["metadata"]["stale_upstream"] == {
        "kind": "outline",
        "item_id": None,
    }

    approval_service.approve_revision("demo", scenes_ref, scenes.revision_id)
    refreshed = TopicWorkspaceService(
        output_dir,
        revision_store=revision_store,
        approval_store=approval_store,
    ).load_workspace("demo").to_dict()

    assert _artifact(refreshed, "scenes")["is_stale"] is False


def _artifact(data, kind, item_id=None):
    for artifact in data["artifacts"]:
        ref = artifact["artifact_ref"]
        if ref["kind"] == kind and ref["item_id"] == item_id:
            return artifact
    raise AssertionError(f"artifact not found: {kind}/{item_id}")


def _prompt(data, stage):
    for prompt in data["prompts"]:
        if prompt["stage"] == stage:
            return prompt
    raise AssertionError(f"prompt not found: {stage}")


def _ids(*values):
    iterator = iter(values)
    return lambda: next(iterator)
