from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from difflib import unified_diff
import re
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
        activate: bool = True,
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
        if activate:
            self.activate_template(topic, revision.stage, revision.revision_id)
        return revision

    def activate_template(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str,
    ) -> PromptTemplateRevision:
        revision = self.store.load_revision(topic, stage, revision_id)
        self.store.save_current_pointer(
            topic,
            revision.stage,
            revision.revision_id,
            updated_at=_format_timestamp(self.clock()),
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
        return self.activate_template(topic, stage, revision_id)

    def validate_template(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str | None = None,
    ) -> dict[str, Any]:
        revision = (
            self.store.load_revision(topic, stage, revision_id)
            if revision_id
            else self.get_current_template(topic, stage)
        )
        variables = sorted(
            set(_template_variables(revision.system_template))
            | set(_template_variables(revision.user_template))
        )
        declared = sorted(revision.variables_schema)
        undeclared = sorted(set(variables) - set(declared))
        unused = sorted(set(declared) - set(variables))
        return {
            "valid": not undeclared,
            "revision_id": revision.revision_id,
            "stage": revision.stage.value,
            "variables": variables,
            "undeclared_variables": undeclared,
            "unused_variables": unused,
        }

    def diff_templates(
        self,
        topic: str,
        stage: PromptStage,
        from_revision_id: str,
        to_revision_id: str,
    ) -> dict[str, Any]:
        before = self.store.load_revision(topic, stage, from_revision_id)
        after = self.store.load_revision(topic, stage, to_revision_id)
        before_text = _combined_template(before)
        after_text = _combined_template(after)
        return {
            "stage": PromptStage(stage).value,
            "from_revision_id": before.revision_id,
            "to_revision_id": after.revision_id,
            "changed": before.content_sha256 != after.content_sha256,
            "diff": "".join(
                unified_diff(
                    before_text.splitlines(keepends=True),
                    after_text.splitlines(keepends=True),
                    fromfile=before.revision_id,
                    tofile=after.revision_id,
                )
            ),
        }

    def reset_template(self, topic: str, stage: PromptStage) -> dict[str, Any]:
        pointer = self.store.current_pointer_path(topic, stage)
        if pointer.exists():
            pointer.unlink()
        return {
            "topic": topic,
            "stage": PromptStage(stage).value,
            "active_source": "built_in_default",
        }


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


_VARIABLE_RE = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*}}")


def _template_variables(template: str) -> list[str]:
    return [match.group(1).split(".", 1)[0] for match in _VARIABLE_RE.finditer(template)]


def _combined_template(revision: PromptTemplateRevision) -> str:
    return (
        f"[SYSTEM]\n{revision.system_template.rstrip()}\n\n"
        f"[USER]\n{revision.user_template.rstrip()}\n"
    )
