"""Manage scene plan edits and the ordering of individual scenes."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.workspace.artifact_editor import (
    ArtifactEditorService,
    ArtifactEditorState,
)
from core.application.workspace.dtos import (
    ApprovalRequest,
    ApprovalResult,
    DraftSaveRequest,
    DraftSaveResult,
    SceneDTO,
    SceneListDTO,
)
from core.application.workspace.scene_identity import SceneIdentityService
from core.domain.artifacts.errors import ArtifactConflictError
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.production.content.text_generation.models import (
    OutlineDocument,
    ScenesDocument,
)
from core.production.content.text_generation.validators import (
    validate_outline,
    validate_scenes,
)
from exceptions.validation import ValidationError


class SceneEditorService:
    def __init__(
        self,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
        identity_service: SceneIdentityService | None = None,
    ) -> None:
        self.editor = editor or ArtifactEditorService(output_dir)
        self.identity_service = identity_service or SceneIdentityService(
            self.editor.output_dir,
            self.editor,
        )
        self.compatibility = ArtifactCompatibilityService(
            self.editor.output_dir,
            self.editor.resolution_service,
        )
        self.scene_plan_ref = ArtifactRef(ArtifactKind.SCENE_PLAN)

    def list_scenes(self, topic_id: str) -> SceneListDTO:
        self.identity_service.ensure_stable_scene_ids(topic_id)
        plan_state = self.editor.get_state(
            topic_id,
            self.scene_plan_ref,
            allow_missing=True,
        )
        if plan_state.content is None:
            return SceneListDTO(
                topic_id=topic_id,
                scenes=(),
                scene_plan_summary=self.editor.summary_from_state(
                    plan_state
                ),
                scene_plan_content_sha256=None,
            )
        document = _require_scene_document(plan_state.content, topic_id)
        scenes = tuple(
            self._scene_dto(
                topic_id,
                scene["id"],
                plan_scene=scene,
                soft_deleted=False,
            )
            for scene in document["scenes"]
        )
        return SceneListDTO(
            topic_id=topic_id,
            scenes=scenes,
            scene_plan_summary=self.editor.summary_from_state(plan_state),
            scene_plan_content_sha256=plan_state.content_sha256,
        )

    def get_scene(self, topic_id: str, scene_id: str) -> SceneDTO:
        artifact_ref = _scene_ref(scene_id)
        scene_list = self.list_scenes(topic_id)
        for scene in scene_list.scenes:
            if scene.scene_id == scene_id:
                return scene
        state = self.editor.get_state(
            topic_id,
            artifact_ref,
            allow_missing=True,
        )
        if state.content is None:
            raise ValidationError(f"scene not found: {scene_id}")
        return self._scene_dto(
            topic_id,
            scene_id,
            plan_scene=None,
            soft_deleted=True,
            state=state,
        )

    def save_scene_draft(
        self,
        topic_id: str,
        scene_id: str,
        request: DraftSaveRequest,
    ) -> DraftSaveResult:
        plan_scene = self._active_plan_scene(topic_id, scene_id)
        return self.editor.save_draft(
            topic_id,
            _scene_ref(scene_id),
            request,
            validate_content=lambda content: _validate_scene_content(
                topic_id,
                scene_id,
                content,
                order=plan_scene["order"],
                outline=self._outline(topic_id),
            ),
        )

    def add_scene(
        self,
        topic_id: str,
        scene_content: dict[str, Any],
        *,
        expected_scene_plan_content_sha256: str,
        updated_by: str = "workspace",
    ) -> SceneDTO:
        scene_list = self.list_scenes(topic_id)
        if (
            scene_list.scene_plan_content_sha256
            != expected_scene_plan_content_sha256
        ):
            raise ArtifactConflictError(
                "scene plan changed since it was loaded"
            )
        scene_id = _new_scene_id()
        if "id" in scene_content and scene_content["id"] not in {
            None,
            "",
        }:
            scene_id = _scene_ref(str(scene_content["id"])).artifact_id
        if any(scene.scene_id == scene_id for scene in scene_list.scenes):
            raise ValidationError(f"scene already exists: {scene_id}")

        content = dict(scene_content)
        content["id"] = scene_id
        content["order"] = len(scene_list.scenes) + 1
        content.setdefault("narration", "")
        content.setdefault("status", "planned")
        content.setdefault("fact_claim_ids", [])
        validated = _validate_scene_content(
            topic_id,
            scene_id,
            content,
            order=content["order"],
            outline=self._outline(topic_id),
        )
        plan = self._plan_document(topic_id)
        plan["scenes"].append(validated)
        self._save_plan_draft(
            topic_id,
            plan,
            expected_scene_plan_content_sha256,
            updated_by=updated_by,
            metadata={"scene_added": scene_id},
        )

        artifact_ref = _scene_ref(scene_id)
        revision = self.editor.revision_service.create_revision(
            topic_id,
            artifact_ref,
            validated,
            source=ArtifactSource.MANUAL_EDIT,
            status=ArtifactStatus.CREATED,
            metadata={"workspace_scene_created": True},
        )
        self.editor.draft_service.create_draft_from_revision(
            topic_id,
            artifact_ref,
            revision.revision_id,
            metadata={"workspace_scene_created": True},
            updated_by=updated_by,
        )
        return self.get_scene(topic_id, scene_id)

    def delete_scene(
        self,
        topic_id: str,
        scene_id: str,
        *,
        expected_scene_plan_content_sha256: str,
        expected_scene_content_sha256: str,
        confirm: bool,
        updated_by: str = "workspace",
    ) -> SceneDTO:
        if confirm is not True:
            raise ValidationError(
                "scene deletion requires confirm=true"
            )
        scene_list = self.list_scenes(topic_id)
        if (
            scene_list.scene_plan_content_sha256
            != expected_scene_plan_content_sha256
        ):
            raise ArtifactConflictError(
                "scene plan changed since it was loaded"
            )
        target = next(
            (
                scene
                for scene in scene_list.scenes
                if scene.scene_id == scene_id
            ),
            None,
        )
        if target is None:
            raise ValidationError(f"active scene not found: {scene_id}")
        if target.summary.content_sha256 != expected_scene_content_sha256:
            raise ArtifactConflictError(
                "scene changed since it was loaded"
            )
        if len(scene_list.scenes) <= 1:
            raise ValidationError("the last active scene cannot be deleted")

        plan = self._plan_document(topic_id)
        plan["scenes"] = [
            scene
            for scene in plan["scenes"]
            if scene["id"] != scene_id
        ]
        _renumber_scenes(plan["scenes"])
        self._save_plan_draft(
            topic_id,
            plan,
            expected_scene_plan_content_sha256,
            updated_by=updated_by,
            metadata={
                "scene_soft_deleted": scene_id,
                "deletion_semantics": "removed_from_active_scene_plan",
            },
        )
        self.editor.save_draft(
            topic_id,
            _scene_ref(scene_id),
            DraftSaveRequest(
                content=target.scene,
                expected_content_sha256=expected_scene_content_sha256,
                updated_by=updated_by,
            ),
            validate_content=lambda content: _require_scene_object(content),
            metadata={
                "soft_deleted": True,
                "deletion_semantics": "removed_from_active_scene_plan",
            },
        )
        return self.get_scene(topic_id, scene_id)

    def reorder_scenes(
        self,
        topic_id: str,
        scene_ids: list[str],
        *,
        expected_scene_plan_content_sha256: str,
        updated_by: str = "workspace",
    ) -> SceneListDTO:
        scene_list = self.list_scenes(topic_id)
        if (
            scene_list.scene_plan_content_sha256
            != expected_scene_plan_content_sha256
        ):
            raise ArtifactConflictError(
                "scene plan changed since it was loaded"
            )
        if len(scene_ids) != len(set(scene_ids)):
            raise ValidationError("scene_ids must not contain duplicates")
        current_ids = [scene.scene_id for scene in scene_list.scenes]
        if set(scene_ids) != set(current_ids) or len(scene_ids) != len(
            current_ids
        ):
            raise ValidationError(
                "scene_ids must contain every active scene exactly once"
            )
        plan = self._plan_document(topic_id)
        by_id = {scene["id"]: scene for scene in plan["scenes"]}
        plan["scenes"] = [by_id[scene_id] for scene_id in scene_ids]
        _renumber_scenes(plan["scenes"])
        self._save_plan_draft(
            topic_id,
            plan,
            expected_scene_plan_content_sha256,
            updated_by=updated_by,
            metadata={"scene_order_changed": True},
        )
        return self.list_scenes(topic_id)

    def approve_scene(
        self,
        topic_id: str,
        scene_id: str,
        request: ApprovalRequest,
    ) -> ApprovalResult:
        plan_scene = self._active_plan_scene(topic_id, scene_id)
        state = self.editor.get_state(topic_id, _scene_ref(scene_id))
        if state.draft is not None and isinstance(state.content, dict):
            normalized = dict(state.content)
            normalized["order"] = plan_scene["order"]
            if normalized != state.content:
                self.editor.save_draft(
                    topic_id,
                    _scene_ref(scene_id),
                    DraftSaveRequest(
                        content=normalized,
                        expected_content_sha256=state.content_sha256 or "",
                        base_revision_id=state.draft.base_revision_id,
                        base_content_sha256=(
                            state.draft.base_content_sha256
                        ),
                        updated_by=request.approved_by,
                    ),
                    validate_content=lambda content: _validate_scene_content(
                        topic_id,
                        scene_id,
                        content,
                        order=plan_scene["order"],
                        outline=self._outline(topic_id),
                    ),
                )
                request = ApprovalRequest(
                    approved_by=request.approved_by,
                    comment=request.comment,
                    expected_current_content_sha256=(
                        self.editor.get_state(
                            topic_id,
                            _scene_ref(scene_id),
                        ).content_sha256
                    ),
                )
        return self.editor.approve(
            topic_id,
            _scene_ref(scene_id),
            request,
        )

    def approve_all_scenes(
        self,
        topic_id: str,
        *,
        approved_by: str = "workspace",
        comment: str | None = None,
    ) -> dict[str, Any]:
        scene_list = self.list_scenes(topic_id)
        scene_approvals: list[ApprovalResult] = []
        composed_scenes: list[dict[str, Any]] = []
        for scene in scene_list.scenes:
            state = self.editor.get_state(
                topic_id,
                _scene_ref(scene.scene_id),
            )
            if state.draft is not None:
                request = ApprovalRequest(
                    expected_current_content_sha256=state.content_sha256,
                    approved_by=approved_by,
                    comment=comment,
                )
            else:
                request = ApprovalRequest(
                    revision_id=state.target_id,
                    approved_by=approved_by,
                    comment=comment,
                )
            scene_approvals.append(
                self.approve_scene(topic_id, scene.scene_id, request)
            )
            approved = self.editor.approval_service.get_approved_artifact(
                topic_id,
                _scene_ref(scene.scene_id),
            )
            approved_content = dict(approved.content)
            approved_content["order"] = len(composed_scenes) + 1
            composed_scenes.append(approved_content)

        plan_state = self.editor.get_state(topic_id, self.scene_plan_ref)
        plan = {"topic": topic_id, "scenes": composed_scenes}
        plan_result = self._save_plan_draft(
            topic_id,
            plan,
            plan_state.content_sha256 or "",
            updated_by=approved_by,
            metadata={"approved_all_scenes": True},
        )
        plan_approval = self.editor.approve(
            topic_id,
            self.scene_plan_ref,
            ApprovalRequest(
                expected_current_content_sha256=(
                    plan_result.current_content_sha256
                ),
                approved_by=approved_by,
                comment=comment,
            ),
        )
        self.compatibility.materialize_active(
            topic_id,
            self.scene_plan_ref,
        )
        return {
            "scene_approvals": [
                approval.to_dict() for approval in scene_approvals
            ],
            "scene_plan_approval": plan_approval.to_dict(),
        }

    def _scene_dto(
        self,
        topic_id: str,
        scene_id: str,
        *,
        plan_scene: dict[str, Any] | None,
        soft_deleted: bool,
        state: ArtifactEditorState | None = None,
    ) -> SceneDTO:
        state = state or self.editor.get_state(
            topic_id,
            _scene_ref(scene_id),
            allow_missing=True,
        )
        content = state.content if state.content is not None else plan_scene
        if content is not None and not isinstance(content, dict):
            raise ValidationError("scene content must be an object")
        projected = dict(content) if content is not None else None
        if projected is not None:
            projected["id"] = scene_id
            if plan_scene is not None:
                projected["order"] = plan_scene["order"]
        return SceneDTO(
            topic_id=topic_id,
            scene_id=scene_id,
            scene=projected,
            summary=self.editor.summary_from_state(state),
            soft_deleted=soft_deleted,
        )

    def _active_plan_scene(
        self,
        topic_id: str,
        scene_id: str,
    ) -> dict[str, Any]:
        for scene in self._plan_document(topic_id)["scenes"]:
            if scene["id"] == scene_id:
                return scene
        raise ValidationError(f"active scene not found: {scene_id}")

    def _plan_document(self, topic_id: str) -> dict[str, Any]:
        self.identity_service.ensure_stable_scene_ids(topic_id)
        state = self.editor.get_state(topic_id, self.scene_plan_ref)
        return _require_scene_document(state.content, topic_id)

    def _save_plan_draft(
        self,
        topic_id: str,
        content: dict[str, Any],
        expected_content_sha256: str,
        *,
        updated_by: str,
        metadata: dict[str, Any],
    ) -> DraftSaveResult:
        return self.editor.save_draft(
            topic_id,
            self.scene_plan_ref,
            DraftSaveRequest(
                content=content,
                expected_content_sha256=expected_content_sha256,
                updated_by=updated_by,
            ),
            validate_content=lambda value: _validate_scene_document(
                topic_id,
                value,
                self._outline(topic_id),
            ),
            metadata=metadata,
        )

    def _outline(self, topic_id: str) -> OutlineDocument:
        state = self.editor.get_state(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
        )
        if not isinstance(state.content, dict):
            raise ValidationError("outline content must be an object")
        try:
            outline = OutlineDocument.from_dict(state.content)
        except (TypeError, ValueError) as exc:
            raise ValidationError(f"invalid outline content: {exc}") from exc
        validate_outline(outline, expected_topic=topic_id)
        return outline


def _scene_ref(scene_id: str) -> ArtifactRef:
    try:
        return ArtifactRef(ArtifactKind.SCENE, scene_id)
    except (TypeError, ValueError) as exc:
        raise ValidationError(str(exc)) from exc


def _new_scene_id() -> str:
    return f"scene_{uuid4().hex[:12]}"


def _require_scene_document(
    content: Any,
    topic_id: str,
) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError("scene plan content must be an object")
    document = {
        "topic": content.get("topic"),
        "scenes": [
            dict(scene)
            for scene in content.get("scenes", [])
            if isinstance(scene, dict)
        ],
    }
    if document["topic"] != topic_id:
        raise ValidationError("scene plan topic does not match workspace")
    if len(document["scenes"]) != len(content.get("scenes", [])):
        raise ValidationError("scene plan entries must be objects")
    return document


def _validate_scene_document(
    topic_id: str,
    content: Any,
    outline: OutlineDocument,
) -> dict[str, Any]:
    document = _require_scene_document(content, topic_id)
    try:
        scenes = ScenesDocument.from_dict(document)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"invalid scene plan content: {exc}") from exc
    validate_scenes(scenes, expected_topic=topic_id)
    section_ids = {section.id for section in outline.sections}
    for scene in scenes.scenes:
        if scene.section_id not in section_ids:
            raise ValidationError(
                f"scene references unknown outline section: "
                f"{scene.id} -> {scene.section_id}"
            )
    return scenes.to_dict()


def _validate_scene_content(
    topic_id: str,
    scene_id: str,
    content: Any,
    *,
    order: int,
    outline: OutlineDocument,
) -> dict[str, Any]:
    scene_data = _require_scene_object(content)
    if scene_data.get("id") != scene_id:
        raise ValidationError("scene id cannot be changed")
    scene_data["order"] = order
    document = _validate_scene_document(
        topic_id,
        {"topic": topic_id, "scenes": [dict(scene_data, order=1)]},
        outline,
    )
    validated = document["scenes"][0]
    validated["order"] = order
    return validated


def _require_scene_object(content: Any) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError("scene content must be an object")
    return dict(content)


def _renumber_scenes(scenes: list[dict[str, Any]]) -> None:
    for index, scene in enumerate(scenes, start=1):
        scene["order"] = index
