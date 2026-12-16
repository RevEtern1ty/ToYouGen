"""Edit the script associated with a single scene."""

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
    SceneDTO,
    SceneScriptDTO,
)
from core.application.workspace.scene_editor import SceneEditorService
from core.domain.artifacts.errors import ArtifactNotAvailableError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.production.content.text_generation.models import (
    ScenePlan,
    SceneScript,
)
from core.production.content.text_generation.validators import (
    validate_scene_script_against_plan,
)
from exceptions.validation import ValidationError


MISSING_CONTENT_SHA256 = "0" * 64


class SceneScriptEditorService:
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

    def get_scene_script(
        self,
        topic_id: str,
        scene_id: str,
    ) -> SceneScriptDTO:
        scene = self.scene_editor.get_scene(topic_id, scene_id)
        return self.get_scene_script_for_active_scene(topic_id, scene)

    def get_scene_script_for_active_scene(
        self,
        topic_id: str,
        scene: SceneDTO,
    ) -> SceneScriptDTO:
        if (
            scene.topic_id != topic_id
            or scene.soft_deleted
            or scene.scene is None
        ):
            raise ValidationError("active scene does not match the workspace")
        scene_id = scene.scene_id
        state = self.editor.get_state(
            topic_id,
            _scene_script_ref(scene_id),
            allow_missing=True,
        )
        if state.content is not None and not isinstance(state.content, dict):
            raise ValidationError("scene script content must be an object")
        return SceneScriptDTO(
            topic_id=topic_id,
            scene_id=scene_id,
            scene_script=(
                dict(state.content)
                if isinstance(state.content, dict)
                else None
            ),
            summary=self.editor.summary_from_state(state),
        )

    def save_scene_script_draft(
        self,
        topic_id: str,
        scene_id: str,
        request: DraftSaveRequest,
    ) -> DraftSaveResult:
        scene = self._active_scene_plan(topic_id, scene_id)
        content = _validate_scene_script_content(
            scene_id,
            request.content,
            scene,
        )
        artifact_ref = _scene_script_ref(scene_id)
        state = self.editor.get_state(
            topic_id,
            artifact_ref,
            allow_missing=True,
        )
        if state.content is None:
            if request.expected_content_sha256 != MISSING_CONTENT_SHA256:
                raise ValidationError(
                    "expected_content_sha256 must be 64 zeroes "
                    "when creating a missing scene script"
                )
            revision = self.editor.revision_service.create_revision(
                topic_id,
                artifact_ref,
                content,
                source=ArtifactSource.MANUAL_EDIT,
                status=ArtifactStatus.CREATED,
                metadata={"workspace_scene_script_created": True},
            )
            draft = self.editor.draft_service.create_draft_from_revision(
                topic_id,
                artifact_ref,
                revision.revision_id,
                metadata={
                    "editor_state": request.editor_state,
                    "workspace_scene_script_created": True,
                },
                updated_by=request.updated_by,
            )
            return DraftSaveResult.from_draft(
                draft,
                self.editor.get_summary(topic_id, artifact_ref),
            )
        return self.editor.save_draft(
            topic_id,
            artifact_ref,
            request,
            validate_content=lambda value: _validate_scene_script_content(
                scene_id,
                value,
                scene,
            ),
        )

    def approve_scene_script(
        self,
        topic_id: str,
        scene_id: str,
        request: ApprovalRequest,
    ) -> ApprovalResult:
        self._active_scene_plan(topic_id, scene_id)
        result = self.editor.approve(
            topic_id,
            _scene_script_ref(scene_id),
            request,
        )
        self._materialize_active_scripts(topic_id)
        return result

    def list_revisions(
        self,
        topic_id: str,
        scene_id: str,
    ) -> list[dict[str, Any]]:
        return [
            revision.to_dict()
            for revision in self.editor.list_revisions(
                topic_id,
                _scene_script_ref(scene_id),
            )
        ]

    def restore_revision(
        self,
        topic_id: str,
        scene_id: str,
        revision_id: str,
        *,
        expected_current_content_sha256: str | None,
        restored_by: str = "workspace",
    ) -> DraftSaveResult:
        self._active_scene_plan(topic_id, scene_id)
        return self.editor.restore_revision(
            topic_id,
            _scene_script_ref(scene_id),
            revision_id,
            expected_current_content_sha256=(
                expected_current_content_sha256
            ),
            restored_by=restored_by,
        )

    def _active_scene_plan(
        self,
        topic_id: str,
        scene_id: str,
    ) -> ScenePlan:
        scene_dto = self.scene_editor.get_scene(topic_id, scene_id)
        if scene_dto.soft_deleted or scene_dto.scene is None:
            raise ValidationError(f"active scene not found: {scene_id}")
        try:
            return ScenePlan.from_dict(scene_dto.scene)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"invalid scene content: {exc}") from exc

    def _materialize_active_scripts(self, topic_id: str) -> None:
        scene_list = self.scene_editor.list_scenes(topic_id)
        document = {
            "topic": topic_id,
            "scenes": [
                {"id": scene.scene_id}
                for scene in scene_list.scenes
            ],
        }
        try:
            self.compatibility.materialize_scene_scripts(topic_id, document)
        except ArtifactNotAvailableError:
            # The compatibility document requires every active scene script.
            return


def _scene_script_ref(scene_id: str) -> ArtifactRef:
    try:
        return ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc


def _validate_scene_script_content(
    scene_id: str,
    content: Any,
    scene: ScenePlan,
) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError("scene script content must be an object")
    normalized = dict(content)
    if normalized.get("id") != scene_id:
        raise ValidationError("scene script id cannot be changed")
    narration = normalized.get("narration")
    if not isinstance(narration, str):
        raise ValidationError("scene script narration must be a string")
    normalized["word_count"] = len(narration.split())
    try:
        script = SceneScript.from_dict(normalized)
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"invalid scene script content: {exc}"
        ) from exc
    validate_scene_script_against_plan(script, scene)
    return script.to_dict()
