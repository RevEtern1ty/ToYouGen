from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.domain.prompts.template import (
    PromptStage,
    PromptTemplateRevision,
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

    def save_template(
        self,
        topic: str,
        stage: PromptStage,
        *,
        system_template: str,
        user_template: str,
        variables_schema: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> PromptTemplateRevision:
        created_at = _format_timestamp(self.clock())
        revision = PromptTemplateRevision(
            revision_id=self.id_factory() if self.id_factory else _new_prompt_revision_id(created_at),
            stage=stage,
            created_at=created_at,
            system_template=system_template,
            user_template=user_template,
            variables_schema=variables_schema or {},
            content_sha256=calculate_template_sha256(
                system_template=system_template,
                user_template=user_template,
                variables_schema=variables_schema or {},
            ),
            metadata=metadata or {},
        )
        self.store.save_revision(topic, revision)
        self.store.save_current_pointer(
            topic,
            revision.stage,
            revision.revision_id,
            updated_at=created_at,
        )
        return revision

    def get_current_template(
        self,
        topic: str,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        return self.store.load_current_revision(topic, stage)

    def list_revisions(
        self,
        topic: str,
        stage: PromptStage,
    ) -> list[PromptTemplateRevision]:
        return self.store.list_revisions(topic, stage)

    def restore_template(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str,
    ) -> PromptTemplateRevision:
        revision = self.store.load_revision(topic, stage, revision_id)
        self.store.save_current_pointer(
            topic,
            stage,
            revision_id,
            updated_at=_format_timestamp(self.clock()),
        )
        return revision


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )


def _new_prompt_revision_id(created_at: str) -> str:
    timestamp = created_at.replace("-", "").replace(":", "").replace("+", "")
    return f"pr_{timestamp}_{uuid4().hex[:8]}"
