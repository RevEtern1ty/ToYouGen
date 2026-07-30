import json

import core.application.topic.topic_initializer as topic_initializer
import core.infrastructure.storage.topic_registry as topic_registry
import core.production.content.assemble_script as assemble_script
import core.production.content.text_generation.artifact_store as artifact_store
import core.service.job_service as job_service
from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.application.artifacts.scene_plan_service import ScenePlanService
from core.application.export.video_package_service import VideoPackageService
from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.application.quality.quality_action_service import QualityActionService
from core.application.topic.project_lifecycle_service import ProjectLifecycleService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.text_generation.generation_service import (
    StructuredTextGenerationService,
)
from core.service.topic_workspace_service import TopicWorkspaceService


class CapturingOutlineProvider:
    model = "acceptance-model"

    def __init__(self, response):
        self.response = response
        self.prompts = []

    def generate_text(self, prompt, *, purpose, config=None):
        self.prompts.append((purpose, prompt))
        return json.dumps(self.response)


def test_mvp_e2e(
    tmp_path,
    monkeypatch,
):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    exports_dir = tmp_path / "exports"
    topics_file = tmp_path / "topics.yaml"
    jobs_dir = tmp_path / "jobs"
    topics_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(topic_initializer, "DATA_DIR", data_dir)
    monkeypatch.setattr(topic_registry, "TOPICS_FILE", topics_file)
    monkeypatch.setattr(artifact_store, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(assemble_script, "OUTPUT_DIR", output_dir)
    monkeypatch.setattr(job_service, "JOBS_DIR", jobs_dir)

    project = ProjectLifecycleService(
        data_dir=data_dir,
        output_dir=output_dir,
    ).create_project("acceptance_demo", title="Acceptance Demo")
    context = (
        "The first verified event happened in 1990. "
        "The second verified event happened in 2000."
    )
    (data_dir / project.id / "context.txt").write_text(context, encoding="utf-8")

    revisions = RevisionStore(output_dir)
    drafts = DraftStore(output_dir)
    approvals = ApprovalStore(output_dir)
    prompts = PromptTemplateStore(output_dir)
    revision_service = ArtifactRevisionService(revisions)
    approval_service = ApprovalService(approvals, revisions, drafts)

    prompt_revision = PromptTemplateService(prompts).save_template(
        project.id,
        PromptStage.OUTLINE,
        system_template="CUSTOM OUTLINE SYSTEM for {{ topic }}",
        user_template="CUSTOM CONTEXT: {{ context_text }}",
        variables_schema={
            "topic": {"type": "string", "required": True},
            "context_text": {"type": "string", "required": True},
        },
    )
    provider = CapturingOutlineProvider(_outline(project.id))
    outline_generation = StructuredTextGenerationService(
        provider=provider,
        output_dir=output_dir,
    )
    generated_outline = outline_generation.generate_outline(
        topic=project.id,
        context_text=context,
        facts_text="",
    )
    assert provider.prompts[0][0] == "outline"
    assert "CUSTOM OUTLINE SYSTEM" in provider.prompts[0][1]
    outline_trace = outline_generation.prompt_trace("outline")
    assert outline_trace["prompt_revision_id"] == prompt_revision.revision_id

    outline_ref = ArtifactRef(ArtifactKind.OUTLINE)
    outline_revision = revision_service.create_revision(
        project.id,
        outline_ref,
        generated_outline,
        prompt_revision_id=outline_trace["prompt_revision_id"],
        provider=outline_trace["provider"],
        model=outline_trace["model"],
        metadata={"render_id": outline_trace["render_id"]},
    )
    edited_outline = {**generated_outline, "title": "Manually Edited Outline"}
    ArtifactDraftService(drafts, revisions).save_current_draft(
        project.id,
        outline_ref,
        base_revision_id=outline_revision.revision_id,
        base_sha256=outline_revision.content_sha256,
        content=edited_outline,
    )
    approval_service.approve_current_draft(project.id, outline_ref)

    mock_generation = StructuredTextGenerationService(
        mock=True,
        output_dir=output_dir,
    )
    generated_scenes = mock_generation.generate_scene_plan(
        topic=project.id,
        outline_json=edited_outline,
        context_text=context,
        facts_text="",
    )
    scenes_ref = ArtifactRef(ArtifactKind.SCENES)
    scenes_revision = revision_service.create_revision(
        project.id,
        scenes_ref,
        generated_scenes,
    )
    reordered = ScenePlanService(
        output_dir,
        revisions,
        drafts,
    ).reorder_scenes(
        project.id,
        base_revision_id=scenes_revision.revision_id,
        base_sha256=scenes_revision.content_sha256,
        scene_ids=["scene_002", "scene_001"],
    )
    reordered.content["scenes"][0]["title"] = "Edited second scene"
    ArtifactDraftService(drafts, revisions).save_current_draft(
        project.id,
        scenes_ref,
        base_revision_id=scenes_revision.revision_id,
        base_sha256=scenes_revision.content_sha256,
        content=reordered.content,
    )
    approval_service.approve_current_draft(project.id, scenes_ref)

    regeneration = SelectiveRegenerationService(output_dir, data_dir)
    first_script = regeneration.regenerate_scene_script(
        project.id,
        "scene_001",
        mock=True,
    )
    first_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_001")
    edited_narration = "A manually edited first scene narration that must survive."
    first_draft_content = {
        **first_script.content,
        "narration": edited_narration,
        "word_count": len(edited_narration.split()),
    }
    ArtifactDraftService(drafts, revisions).save_current_draft(
        project.id,
        first_ref,
        base_revision_id=first_script.revision_id,
        base_sha256=first_script.content_sha256,
        content=first_draft_content,
    )
    second_script = regeneration.regenerate_scene_script(
        project.id,
        "scene_002",
        mock=True,
    )
    assert drafts.load_current_draft(project.id, first_ref).content == first_draft_content
    approval_service.approve_current_draft(project.id, first_ref)
    approval_service.approve_revision(
        project.id,
        ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_002"),
        second_script.revision_id,
    )

    assembled = regeneration.reassemble_final_script(project.id)
    final_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
    assembled_revision = revisions.load_revision(
        project.id,
        final_ref,
        assembled["final_script_revision_id"],
    )
    final_draft_content = assembled_revision.content + "\nManual editor ending.\n"
    ArtifactDraftService(drafts, revisions).save_current_draft(
        project.id,
        final_ref,
        base_revision_id=assembled_revision.revision_id,
        base_sha256=assembled_revision.content_sha256,
        content=final_draft_content,
    )
    approval_service.approve_current_draft(project.id, final_ref)
    approved_final_id = approvals.load_approval(
        project.id,
        final_ref,
    ).approved_target_id
    regeneration.reassemble_final_script(project.id)
    assert drafts.load_current_draft(project.id, final_ref).content == final_draft_content

    quality = QualityActionService(
        output_dir,
        data_dir,
        revision_store=revisions,
        draft_store=drafts,
        approval_store=approvals,
    )
    validation = quality.validate_final_script(project.id)
    fact_check = quality.fact_check_final_script(project.id)
    assert validation.target_id == approved_final_id
    assert fact_check.report["fact_check"]["binding"]["is_current_for_target"] is True
    assert not (output_dir / project.id / "script.txt").exists()

    package = VideoPackageService(
        output_dir,
        data_dir,
        exports_dir,
    ).build(project.id, export_id="acceptance_export")
    assert package.publish_readiness == "READY_WITH_WARNINGS"
    assert (exports_dir / project.id / "acceptance_export" / "manifest.json").is_file()

    running = job_service.start_job(
        ["python", "-m", "cli.main", "doctor"],
        cwd=str(tmp_path),
        python_executable="python",
        used_venv=False,
        topic=project.id,
        operation="acceptance",
    )
    job_service.finish_job(
        running["id"],
        returncode=0,
        stdout="complete",
        stderr="",
        duration_sec=0.1,
    )

    reloaded_workspace = TopicWorkspaceService(
        output_dir,
        RevisionStore(output_dir),
        DraftStore(output_dir),
        ApprovalStore(output_dir),
        PromptTemplateStore(output_dir),
    ).load_workspace(project.id)
    reloaded_job = job_service.job_status(running["id"])
    assert reloaded_workspace.topic == project.id
    outline_prompt = next(
        item for item in reloaded_workspace.prompts if item.stage == "outline"
    )
    assert outline_prompt.current_revision_id == prompt_revision.revision_id
    assert reloaded_job["status"] == job_service.JOB_STATUS_SUCCEEDED
    assert DraftStore(output_dir).load_current_draft(
        project.id,
        final_ref,
    ).content == final_draft_content


def _outline(topic):
    return {
        "topic": topic,
        "title": "Generated Outline",
        "language": "en",
        "target_duration_sec": 120,
        "style": "documentary",
        "sections": [
            {
                "id": "section_001",
                "title": "First event",
                "purpose": "Explain the first event.",
                "key_points": ["The first verified event happened in 1990."],
                "estimated_duration_sec": 60,
            },
            {
                "id": "section_002",
                "title": "Second event",
                "purpose": "Explain the second event.",
                "key_points": ["The second verified event happened in 2000."],
                "estimated_duration_sec": 60,
            },
        ],
    }
