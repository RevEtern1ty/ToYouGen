"""Validate and store the active prompt template for each generation stage."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.application.prompts.renderer import (
    validate_template,
    validate_template_parts,
)
from core.domain.prompts import (
    PromptIntegrityError,
    PromptRenderError,
    PromptScope,
    PromptStage,
    PromptTemplateRevision,
    PromptTemplateSelection,
    PromptValidationResult,
    PromptVariableDefinition,
    calculate_template_sha256,
)
from core.infrastructure.storage.prompt_store import PromptTemplateStore


class PromptTemplateService:
    def __init__(
        self,
        store: PromptTemplateStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.store = store or PromptTemplateStore()
        self.clock = clock or _utc_now
        self.id_factory = id_factory

    def get_default_template(
        self,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        return self.store.load_default_template(PromptStage(stage))

    def get_active_template(
        self,
        topic_id: str,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        stage = PromptStage(stage)
        topic_selection = self.store.load_selection(
            PromptScope.TOPIC,
            stage,
            topic_id=topic_id,
        )
        if topic_selection is not None:
            return self.store.load_revision(
                PromptScope.TOPIC,
                stage,
                topic_selection.prompt_revision_id,
                topic_id=topic_id,
            )

        global_selection = self.store.load_selection(
            PromptScope.GLOBAL,
            stage,
        )
        if global_selection is not None:
            return self.store.load_revision(
                PromptScope.GLOBAL,
                stage,
                global_selection.prompt_revision_id,
            )
        return self.get_default_template(stage)

    def create_template_revision(
        self,
        *,
        stage: PromptStage,
        scope: PromptScope,
        name: str,
        description: str,
        system_template: str,
        user_template: str,
        variable_schema: Mapping[
            str,
            PromptVariableDefinition | Mapping[str, Any],
        ],
        topic_id: str | None = None,
        parent_revision_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> PromptTemplateRevision:
        stage = PromptStage(stage)
        scope = PromptScope(scope)
        if scope == PromptScope.DEFAULT:
            raise PromptIntegrityError("built-in default prompts are read-only")

        validation = validate_template_parts(
            stage=stage,
            system_template=system_template,
            user_template=user_template,
            variable_schema={
                variable_name: (
                    definition
                    if isinstance(definition, PromptVariableDefinition)
                    else PromptVariableDefinition.from_dict(
                        variable_name,
                        definition,
                    )
                )
                for variable_name, definition in variable_schema.items()
            },
        )
        _require_valid(validation)

        if parent_revision_id is None:
            if scope == PromptScope.TOPIC:
                parent_revision_id = self.get_active_template(
                    _require_topic(topic_id),
                    stage,
                ).prompt_revision_id
            else:
                selection = self.store.load_selection(
                    PromptScope.GLOBAL,
                    stage,
                )
                parent_revision_id = (
                    selection.prompt_revision_id
                    if selection is not None
                    else self.get_default_template(stage).prompt_revision_id
                )
        else:
            self.get_template_revision(
                stage,
                parent_revision_id,
                topic_id=topic_id,
            )

        created_at = _format_timestamp(self.clock())
        prompt_revision_id = (
            self.id_factory()
            if self.id_factory is not None
            else _new_prompt_revision_id(stage, created_at)
        )
        content_sha256 = calculate_template_sha256(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
            name=name,
            description=description,
            system_template=system_template,
            user_template=user_template,
            variable_schema=variable_schema,
        )
        revision = PromptTemplateRevision(
            prompt_revision_id=prompt_revision_id,
            stage=stage,
            scope=scope,
            topic_id=topic_id,
            parent_revision_id=parent_revision_id,
            created_at=created_at,
            name=name,
            description=description,
            system_template=system_template,
            user_template=user_template,
            variable_schema=dict(variable_schema),
            content_sha256=content_sha256,
            metadata=dict(metadata or {}),
        )
        self.store.save_revision(revision)
        return revision

    def get_template_revision(
        self,
        stage: PromptStage,
        prompt_revision_id: str,
        *,
        topic_id: str | None = None,
    ) -> PromptTemplateRevision:
        stage = PromptStage(stage)
        default = self.get_default_template(stage)
        if default.prompt_revision_id == prompt_revision_id:
            return default

        if topic_id is not None:
            try:
                return self.store.load_revision(
                    PromptScope.TOPIC,
                    stage,
                    prompt_revision_id,
                    topic_id=topic_id,
                )
            except FileNotFoundError:
                pass
        try:
            return self.store.load_revision(
                PromptScope.GLOBAL,
                stage,
                prompt_revision_id,
            )
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"Prompt revision not found: {prompt_revision_id}"
            ) from exc

    def list_template_revisions(
        self,
        *,
        stage: PromptStage,
        scope: PromptScope,
        topic_id: str | None = None,
    ) -> list[PromptTemplateRevision]:
        return self.store.list_revisions(
            PromptScope(scope),
            PromptStage(stage),
            topic_id=topic_id,
        )

    def select_template_revision(
        self,
        *,
        stage: PromptStage,
        scope: PromptScope,
        prompt_revision_id: str,
        topic_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> PromptTemplateSelection:
        stage = PromptStage(stage)
        scope = PromptScope(scope)
        if scope == PromptScope.DEFAULT:
            raise PromptIntegrityError("default prompts cannot be selected")
        revision = self.store.load_revision(
            scope,
            stage,
            prompt_revision_id,
            topic_id=topic_id,
        )
        selection = PromptTemplateSelection(
            stage=stage,
            scope=scope,
            prompt_revision_id=revision.prompt_revision_id,
            selected_at=_format_timestamp(self.clock()),
            topic_id=topic_id,
            metadata=dict(metadata or {}),
        )
        self.store.save_selection(selection)
        return selection

    def validate_template(
        self,
        revision: PromptTemplateRevision,
    ) -> PromptValidationResult:
        return validate_template(revision)

    def reset_topic_override(
        self,
        topic_id: str,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        self.store.reset_selection(
            PromptScope.TOPIC,
            PromptStage(stage),
            topic_id=topic_id,
        )
        return self.get_active_template(topic_id, stage)

    def reset_global_selection(
        self,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        self.store.reset_selection(PromptScope.GLOBAL, PromptStage(stage))
        return self.get_default_template(stage)


def _require_valid(validation: PromptValidationResult) -> None:
    if not validation.valid:
        raise PromptRenderError("; ".join(validation.errors))


def _require_topic(topic_id: str | None) -> str:
    if topic_id is None:
        raise PromptIntegrityError("topic scope requires topic_id")
    return topic_id


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _new_prompt_revision_id(stage: PromptStage, created_at: str) -> str:
    timestamp = (
        created_at.replace("-", "")
        .replace(":", "")
        .replace(".", "")
        .replace("+", "")
    )
    return f"prompt_{stage.value}_{timestamp}_{uuid4().hex[:8]}"
