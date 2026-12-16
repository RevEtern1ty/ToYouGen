"""Resolve a template and prepare its variables for a render request."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.application.prompts.renderer import render_template
from core.application.prompts.template_service import PromptTemplateService
from core.domain.prompts import (
    PromptStage,
    PromptTemplateRevision,
    RenderedPrompt,
    calculate_rendered_prompt_sha256,
)


class PromptRenderService:
    def __init__(
        self,
        template_service: PromptTemplateService | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.template_service = template_service or PromptTemplateService()
        self.store = self.template_service.store
        self.clock = clock or _utc_now
        self.id_factory = id_factory

    def render_preview(
        self,
        topic_id: str,
        stage: PromptStage,
        variables: Mapping[str, Any],
        *,
        provider: str | None = None,
        model: str | None = None,
    ) -> RenderedPrompt:
        revision = self.template_service.get_active_template(topic_id, stage)
        return self.render_revision(
            revision,
            topic_id=topic_id,
            variables=variables,
            generation_run_id="preview",
            provider=provider,
            model=model,
            metadata={"preview": True},
        )

    def render_for_generation(
        self,
        topic_id: str,
        stage: PromptStage,
        variables: Mapping[str, Any],
        *,
        generation_run_id: str,
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RenderedPrompt:
        revision = self.template_service.get_active_template(topic_id, stage)
        rendered = self.render_revision(
            revision,
            topic_id=topic_id,
            variables=variables,
            generation_run_id=generation_run_id,
            provider=provider,
            model=model,
            metadata=metadata,
        )
        self.persist_rendered_prompt(rendered)
        return rendered

    def render_revision(
        self,
        revision: PromptTemplateRevision,
        *,
        topic_id: str,
        variables: Mapping[str, Any],
        generation_run_id: str,
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> RenderedPrompt:
        system_text, user_text, resolved = render_template(
            revision,
            variables,
        )
        json.dumps(
            resolved,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
        )
        rendered_at = _format_timestamp(self.clock())
        rendered_prompt_id = (
            self.id_factory()
            if self.id_factory is not None
            else _new_rendered_prompt_id(revision.stage, rendered_at)
        )
        return RenderedPrompt(
            rendered_prompt_id=rendered_prompt_id,
            prompt_revision_id=revision.prompt_revision_id,
            topic_id=topic_id,
            stage=revision.stage,
            rendered_at=rendered_at,
            system_text=system_text,
            user_text=user_text,
            variables=resolved,
            content_sha256=calculate_rendered_prompt_sha256(
                system_text,
                user_text,
            ),
            generation_run_id=generation_run_id,
            provider=provider,
            model=model,
            metadata=dict(metadata or {}),
        )

    def persist_rendered_prompt(
        self,
        rendered: RenderedPrompt,
    ) -> tuple[Any, ...]:
        return self.store.persist_rendered_prompt(rendered)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _new_rendered_prompt_id(stage: PromptStage, rendered_at: str) -> str:
    del stage, rendered_at
    return f"rp_{uuid4().hex[:12]}"
