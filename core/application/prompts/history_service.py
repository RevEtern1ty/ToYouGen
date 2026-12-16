"""Inspect and compare saved versions of prompt templates."""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from typing import Any

from core.application.prompts.template_service import PromptTemplateService
from core.domain.prompts import (
    PromptScope,
    PromptStage,
    PromptTemplateRevision,
)


@dataclass(frozen=True)
class PromptRevisionCompareResult:
    stage: PromptStage
    left_revision_id: str
    right_revision_id: str
    changed: bool
    field_changes: tuple[str, ...]
    diff_format: str
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage.value,
            "left_revision_id": self.left_revision_id,
            "right_revision_id": self.right_revision_id,
            "changed": self.changed,
            "field_changes": list(self.field_changes),
            "diff_format": self.diff_format,
            "diff": self.diff,
        }


class PromptHistoryService:
    def __init__(
        self,
        template_service: PromptTemplateService | None = None,
    ) -> None:
        self.template_service = template_service or PromptTemplateService()

    def list_template_revisions(
        self,
        *,
        stage: PromptStage,
        scope: PromptScope,
        topic_id: str | None = None,
    ) -> list[PromptTemplateRevision]:
        return self.template_service.list_template_revisions(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
        )

    def compare_template_revisions(
        self,
        *,
        stage: PromptStage,
        left_revision_id: str,
        right_revision_id: str,
        topic_id: str | None = None,
    ) -> PromptRevisionCompareResult:
        stage = PromptStage(stage)
        left = self.template_service.get_template_revision(
            stage,
            left_revision_id,
            topic_id=topic_id,
        )
        right = self.template_service.get_template_revision(
            stage,
            right_revision_id,
            topic_id=topic_id,
        )
        tracked_fields = (
            "name",
            "description",
            "system_template",
            "user_template",
            "variable_schema",
            "metadata",
        )
        changes = tuple(
            field_name
            for field_name in tracked_fields
            if getattr(left, field_name) != getattr(right, field_name)
        )
        diff = difflib.unified_diff(
            _revision_lines(left),
            _revision_lines(right),
            fromfile=left.prompt_revision_id,
            tofile=right.prompt_revision_id,
            lineterm="",
        )
        return PromptRevisionCompareResult(
            stage=stage,
            left_revision_id=left.prompt_revision_id,
            right_revision_id=right.prompt_revision_id,
            changed=left.content_sha256 != right.content_sha256,
            field_changes=changes,
            diff_format="unified",
            diff="\n".join(diff),
        )

    def restore_template_revision(
        self,
        *,
        stage: PromptStage,
        prompt_revision_id: str,
        scope: PromptScope,
        topic_id: str | None = None,
        restored_by: str = "user",
    ) -> PromptTemplateRevision:
        scope = PromptScope(scope)
        source = self.template_service.get_template_revision(
            stage,
            prompt_revision_id,
            topic_id=topic_id,
        )
        restored = self.template_service.create_template_revision(
            stage=source.stage,
            scope=scope,
            topic_id=topic_id if scope == PromptScope.TOPIC else None,
            parent_revision_id=source.prompt_revision_id,
            name=source.name,
            description=source.description,
            system_template=source.system_template,
            user_template=source.user_template,
            variable_schema=source.variable_schema,
            metadata={
                **source.metadata,
                "restored_from_revision_id": source.prompt_revision_id,
                "restored_by": restored_by,
            },
        )
        self.template_service.select_template_revision(
            stage=restored.stage,
            scope=restored.scope,
            topic_id=restored.topic_id,
            prompt_revision_id=restored.prompt_revision_id,
            metadata={
                "reason": "restore",
                "restored_from_revision_id": source.prompt_revision_id,
            },
        )
        return restored


def _revision_lines(revision: PromptTemplateRevision) -> list[str]:
    payload = {
        "name": revision.name,
        "description": revision.description,
        "system_template": revision.system_template,
        "user_template": revision.user_template,
        "variable_schema": {
            name: definition.to_dict()
            for name, definition in revision.variable_schema.items()
        },
        "metadata": revision.metadata,
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
    ).splitlines()
