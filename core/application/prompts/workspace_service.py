"""Present prompt previews and editing actions to the project workspace."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from core.application.prompts.history_service import PromptHistoryService
from core.application.prompts.render_service import PromptRenderService
from core.application.prompts.template_service import PromptTemplateService
from core.domain.prompts import (
    PromptScope,
    PromptStage,
    PromptTemplateRevision,
    calculate_template_sha256,
)
from core.domain.artifacts.errors import ArtifactConflictError
from exceptions.validation import ValidationError


class PromptWorkspaceService:
    def __init__(
        self,
        template_service: PromptTemplateService | None = None,
        history_service: PromptHistoryService | None = None,
        render_service: PromptRenderService | None = None,
    ) -> None:
        self.templates = template_service or PromptTemplateService()
        self.history = history_service or PromptHistoryService(self.templates)
        self.render = render_service or PromptRenderService(self.templates)

    def list_stages(self, topic_id: str) -> dict[str, Any]:
        return {
            "topic_id": topic_id,
            "stages": [
                self.get_stage(topic_id, stage.value)
                for stage in (
                    PromptStage.OUTLINE,
                    PromptStage.SCENE_PLAN,
                    PromptStage.SCENE_SCRIPT,
                )
            ],
        }

    def get_stage(self, topic_id: str, stage_name: str) -> dict[str, Any]:
        stage = _stage(stage_name)
        active = self.templates.get_active_template(topic_id, stage)
        validation = self.templates.validate_template(active)
        return {
            "topic_id": topic_id,
            "stage": stage.value,
            "active": active.to_dict(),
            "validation": validation.to_dict(),
            "history_count": len(self._history(topic_id, stage)),
        }

    def save_revision(
        self,
        topic_id: str,
        stage_name: str,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        stage = _stage(stage_name)
        active = self.templates.get_active_template(topic_id, stage)
        expected = _required_string(data, "expected_content_sha256")
        if active.content_sha256 != expected:
            raise ArtifactConflictError(
                "prompt changed since it was loaded"
            )
        variable_schema = _required_mapping(data, "variable_schema")
        revision = self.templates.create_template_revision(
            stage=stage,
            scope=PromptScope.TOPIC,
            topic_id=topic_id,
            parent_revision_id=active.prompt_revision_id,
            name=_required_string(data, "name"),
            description=_string(data, "description", default=""),
            system_template=_string(
                data,
                "system_template",
                default="",
            ),
            user_template=_string(data, "user_template", default=""),
            variable_schema=variable_schema,
            metadata={"saved_by": "browser_workspace"},
        )
        self.templates.select_template_revision(
            stage=stage,
            scope=PromptScope.TOPIC,
            topic_id=topic_id,
            prompt_revision_id=revision.prompt_revision_id,
            metadata={"reason": "browser_save"},
        )
        return self.get_stage(topic_id, stage.value)

    def preview(
        self,
        topic_id: str,
        stage_name: str,
        data: Mapping[str, Any],
    ) -> dict[str, Any]:
        stage = _stage(stage_name)
        active = self.templates.get_active_template(topic_id, stage)
        name = _string(data, "name", default=active.name)
        description = _string(
            data,
            "description",
            default=active.description,
        )
        system_template = _string(
            data,
            "system_template",
            default=active.system_template,
        )
        user_template = _string(
            data,
            "user_template",
            default=active.user_template,
        )
        variable_schema = data.get(
            "variable_schema",
            {
                key: value.to_dict()
                for key, value in active.variable_schema.items()
            },
        )
        if not isinstance(variable_schema, Mapping):
            raise ValidationError("variable_schema must be an object")
        preview = PromptTemplateRevision(
            prompt_revision_id="preview",
            stage=stage,
            scope=PromptScope.TOPIC,
            topic_id=topic_id,
            parent_revision_id=active.prompt_revision_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            name=name,
            description=description,
            system_template=system_template,
            user_template=user_template,
            variable_schema=dict(variable_schema),
            content_sha256=calculate_template_sha256(
                stage=stage,
                scope=PromptScope.TOPIC,
                topic_id=topic_id,
                name=name,
                description=description,
                system_template=system_template,
                user_template=user_template,
                variable_schema=variable_schema,
            ),
        )
        variables = data.get("variables", {})
        if not isinstance(variables, Mapping):
            raise ValidationError("variables must be an object")
        rendered = self.render.render_revision(
            preview,
            topic_id=topic_id,
            variables=variables,
            generation_run_id="preview",
            metadata={"preview": True},
        )
        return rendered.to_dict()

    def list_history(
        self,
        topic_id: str,
        stage_name: str,
    ) -> dict[str, Any]:
        stage = _stage(stage_name)
        return {
            "topic_id": topic_id,
            "stage": stage.value,
            "revisions": [
                revision.to_dict()
                for revision in self._history(topic_id, stage)
            ],
        }

    def compare(
        self,
        topic_id: str,
        stage_name: str,
        left_revision_id: str,
        right_revision_id: str,
    ) -> dict[str, Any]:
        return self.history.compare_template_revisions(
            stage=_stage(stage_name),
            topic_id=topic_id,
            left_revision_id=left_revision_id,
            right_revision_id=right_revision_id,
        ).to_dict()

    def restore(
        self,
        topic_id: str,
        stage_name: str,
        *,
        prompt_revision_id: str,
        expected_content_sha256: str,
    ) -> dict[str, Any]:
        stage = _stage(stage_name)
        self._require_current_hash(topic_id, stage, expected_content_sha256)
        self.history.restore_template_revision(
            stage=stage,
            prompt_revision_id=prompt_revision_id,
            scope=PromptScope.TOPIC,
            topic_id=topic_id,
            restored_by="browser_workspace",
        )
        return self.get_stage(topic_id, stage.value)

    def reset(
        self,
        topic_id: str,
        stage_name: str,
        *,
        expected_content_sha256: str,
    ) -> dict[str, Any]:
        stage = _stage(stage_name)
        self._require_current_hash(topic_id, stage, expected_content_sha256)
        self.templates.reset_topic_override(topic_id, stage)
        return self.get_stage(topic_id, stage.value)

    def _history(
        self,
        topic_id: str,
        stage: PromptStage,
    ) -> list[PromptTemplateRevision]:
        revisions = [
            self.templates.get_default_template(stage),
            *self.history.list_template_revisions(
                stage=stage,
                scope=PromptScope.TOPIC,
                topic_id=topic_id,
            ),
        ]
        by_id = {
            revision.prompt_revision_id: revision for revision in revisions
        }
        return sorted(
            by_id.values(),
            key=lambda revision: (
                revision.created_at,
                revision.prompt_revision_id,
            ),
        )

    def _require_current_hash(
        self,
        topic_id: str,
        stage: PromptStage,
        expected: str,
    ) -> None:
        current = self.templates.get_active_template(topic_id, stage)
        if current.content_sha256 != expected:
            raise ArtifactConflictError(
                "prompt changed since it was loaded"
            )


def _stage(value: str) -> PromptStage:
    try:
        stage = PromptStage(value)
    except ValueError as exc:
        raise ValidationError(f"unsupported prompt stage: {value}") from exc
    if stage not in {
        PromptStage.OUTLINE,
        PromptStage.SCENE_PLAN,
        PromptStage.SCENE_SCRIPT,
    }:
        raise ValidationError(f"unsupported browser prompt stage: {value}")
    return stage


def _required_string(data: Mapping[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def _string(
    data: Mapping[str, Any],
    field: str,
    *,
    default: str,
) -> str:
    value = data.get(field, default)
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string")
    return value


def _required_mapping(
    data: Mapping[str, Any],
    field: str,
) -> dict[str, Any]:
    value = data.get(field)
    if not isinstance(value, Mapping):
        raise ValidationError(f"{field} must be an object")
    return dict(value)
