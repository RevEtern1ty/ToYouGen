"""Edit and approve the assembled script for a project."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.dtos import (
    ApprovalRequest,
    ApprovalResult,
    DraftSaveRequest,
    DraftSaveResult,
    FinalScriptDTO,
    RevisionSummaryDTO,
)
from core.application.workspace.scene_editor import SceneEditorService
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.production.content.assemble_script import _assemble_script
from core.production.content.text_generation.models import (
    ScenePlan,
    SceneScript,
    SceneScriptsDocument,
)
from core.production.content.text_generation.validators import (
    validate_assembled_script,
    validate_scene_script_against_plan,
)
from exceptions.validation import ValidationError


MISSING_CONTENT_SHA256 = "0" * 64


class FinalScriptEditorService:
    def __init__(
        self,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
        scene_editor: SceneEditorService | None = None,
    ) -> None:
        self.editor = editor or ArtifactEditorService(output_dir)
        self.scene_editor = scene_editor or SceneEditorService(
            self.editor.output_dir,
            self.editor,
        )
        self.compatibility = ArtifactCompatibilityService(
            self.editor.output_dir,
            self.editor.resolution_service,
        )
        self.artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)

    def get_final_script(self, topic_id: str) -> FinalScriptDTO:
        state = self.editor.get_state(
            topic_id,
            self.artifact_ref,
            allow_missing=True,
        )
        content = state.content
        if content is not None and not isinstance(content, str):
            raise ValidationError("final script content must be a string")
        return FinalScriptDTO(
            topic_id=topic_id,
            final_script=content,
            summary=self.editor.summary_from_state(state),
        )

    def save_final_script_draft(
        self,
        topic_id: str,
        request: DraftSaveRequest,
    ) -> DraftSaveResult:
        state = self.editor.get_state(
            topic_id,
            self.artifact_ref,
            allow_missing=True,
        )
        if state.content is None:
            if request.expected_content_sha256 != MISSING_CONTENT_SHA256:
                raise ValidationError(
                    "expected_content_sha256 must be 64 zeroes "
                    "when creating a missing final script"
                )
            content = _validate_final_script(request.content)
            revision = self.editor.revision_service.create_revision(
                topic_id,
                self.artifact_ref,
                content,
                source=ArtifactSource.MANUAL_EDIT,
                status=ArtifactStatus.CREATED,
                metadata={"workspace_final_script_created": True},
            )
            draft = self.editor.draft_service.create_draft_from_revision(
                topic_id,
                self.artifact_ref,
                revision.revision_id,
                metadata={
                    "editor_state": request.editor_state,
                    "workspace_final_script_created": True,
                },
                updated_by=request.updated_by,
            )
            return DraftSaveResult.from_draft(
                draft,
                self.editor.get_summary(topic_id, self.artifact_ref),
            )
        return self.editor.save_draft(
            topic_id,
            self.artifact_ref,
            request,
            validate_content=_validate_final_script,
        )

    def approve_final_script(
        self,
        topic_id: str,
        request: ApprovalRequest,
    ) -> ApprovalResult:
        result = self.editor.approve(
            topic_id,
            self.artifact_ref,
            request,
        )
        self.compatibility.materialize_active(
            topic_id,
            self.artifact_ref,
        )
        return result

    def assemble_from_approved_scene_scripts(
        self,
        topic_id: str,
    ) -> dict[str, Any]:
        scene_list = self.scene_editor.list_scenes(topic_id)
        if not scene_list.scenes:
            raise ValidationError(
                "at least one active scene is required for assembly"
            )
        scripts: list[SceneScript] = []
        source_revisions: dict[str, str] = {}
        for scene in scene_list.scenes:
            artifact_ref = ArtifactRef(
                ArtifactKind.SCENE_SCRIPT,
                scene.scene_id,
            )
            approval = self._current_approval(topic_id, artifact_ref)
            revision = self.editor.revision_store.load_revision(
                topic_id,
                artifact_ref,
                approval.approved_revision_id,
            )
            if not isinstance(revision.content, dict):
                raise ValidationError(
                    "approved scene script content must be an object: "
                    f"{scene.scene_id}"
                )
            try:
                script = SceneScript.from_dict(revision.content)
                if scene.scene is None:
                    raise ValidationError(
                        f"active scene content is missing: {scene.scene_id}"
                    )
                plan = ScenePlan.from_dict(scene.scene)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"invalid approved scene script: {scene.scene_id}: "
                    f"{exc}"
                ) from exc
            validate_scene_script_against_plan(script, plan)
            scripts.append(script)
            source_revisions[scene.scene_id] = revision.revision_id

        outline = self.editor.resolution_service.resolve(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
            allow_legacy_fallback=True,
            allow_stale_approval=False,
        ).content
        if not isinstance(outline, dict):
            raise ValidationError("outline content must be an object")
        title = str(outline.get("title") or "").strip()
        if not title:
            raise ValidationError("selected outline title is empty")

        document = SceneScriptsDocument(
            topic=topic_id,
            scenes=scripts,
        )
        script_text = _assemble_script(
            title=title,
            scene_scripts=document,
        )
        validate_assembled_script(script_text)
        revision = self.editor.revision_service.create_generated_revision(
            topic_id,
            self.artifact_ref,
            script_text,
            provider="workspace_assembly",
            metadata={
                "assembly_source_revisions": source_revisions,
                "preserved_existing_draft": (
                    self.editor.draft_store.current_draft_path(
                        topic_id,
                        self.artifact_ref,
                    ).exists()
                ),
            },
        )
        self.editor.draft_service.refresh_stale_state(
            topic_id,
            self.artifact_ref,
        )
        self.compatibility.materialize_active(
            topic_id,
            self.artifact_ref,
        )
        return {
            "revision": RevisionSummaryDTO.from_revision(
                revision
            ).to_dict(),
            "draft_preserved": self.editor.draft_store.current_draft_path(
                topic_id,
                self.artifact_ref,
            ).exists(),
            "final_script": script_text,
        }

    def list_revisions(self, topic_id: str) -> list[dict[str, Any]]:
        return [
            revision.to_dict()
            for revision in self.editor.list_revisions(
                topic_id,
                self.artifact_ref,
            )
        ]

    def restore_revision(
        self,
        topic_id: str,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None,
        restored_by: str = "workspace",
    ) -> DraftSaveResult:
        return self.editor.restore_revision(
            topic_id,
            self.artifact_ref,
            revision_id,
            expected_current_content_sha256=(
                expected_current_content_sha256
            ),
            restored_by=restored_by,
        )

    def _current_approval(
        self,
        topic_id: str,
        artifact_ref: ArtifactRef,
    ):
        path = self.editor.approval_store.approval_path(
            topic_id,
            artifact_ref,
        )
        if not path.exists():
            raise ValidationError(
                "approved scene script is required: "
                f"{artifact_ref.item_id}"
            )
        approval = self.editor.approval_store.load_approval(
            topic_id,
            artifact_ref,
        )
        if approval.metadata.get("is_stale"):
            raise ValidationError(
                "approved scene script is stale: "
                f"{artifact_ref.item_id}"
            )
        return approval


def _validate_final_script(content: Any) -> str:
    if not isinstance(content, str):
        raise ValidationError("final script content must be a string")
    validate_assembled_script(content)
    return content
