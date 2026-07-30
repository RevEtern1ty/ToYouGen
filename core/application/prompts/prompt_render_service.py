from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from exceptions.validation import ValidationError
from core.domain.prompts.template import PromptStage, RenderedPrompt
from core.infrastructure.storage.prompt_store import PromptTemplateStore


_VARIABLE_RE = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*}}")


class PromptRenderService:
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

    def render(
        self,
        topic: str,
        stage: PromptStage,
        variables: Mapping[str, Any],
    ) -> RenderedPrompt:
        if not isinstance(variables, Mapping):
            raise TypeError("variables must be a mapping")

        template = self.store.load_current_revision(topic, stage)
        _validate_variable_types(template.variables_schema, variables)
        rendered_system = _render_text(template.system_template, variables)
        rendered_user = _render_text(template.user_template, variables)
        combined_text = _combine_prompt(rendered_system, rendered_user)
        rendered_at = _format_timestamp(self.clock())
        rendered = RenderedPrompt(
            render_id=self.id_factory() if self.id_factory else _new_render_id(rendered_at),
            stage=template.stage,
            template_revision_id=template.revision_id,
            rendered_at=rendered_at,
            rendered_system=rendered_system,
            rendered_user=rendered_user,
            combined_text=combined_text,
            variables=dict(variables),
        )
        self.store.save_rendered_prompt(topic, rendered)
        return rendered


def _render_text(template: str, variables: Mapping[str, Any]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        value = _resolve_variable(name, variables)
        return str(value)

    return _VARIABLE_RE.sub(replace, template)


def _resolve_variable(name: str, variables: Mapping[str, Any]) -> Any:
    current: Any = variables
    for part in name.split("."):
        if not isinstance(current, Mapping) or part not in current:
            raise ValidationError(f"Missing prompt variable: {name}")
        current = current[part]
    return current


def _validate_variable_types(
    schema: Mapping[str, Any],
    variables: Mapping[str, Any],
) -> None:
    for name, rule in schema.items():
        if not isinstance(rule, Mapping):
            continue
        required = bool(rule.get("required", False))
        if name not in variables:
            if required:
                raise ValidationError(f"Missing required prompt variable: {name}")
            continue
        expected = rule.get("type")
        expected_type = {
            "string": str,
            "object": Mapping,
            "array": (list, tuple),
            "number": (int, float),
            "integer": int,
            "boolean": bool,
        }.get(expected)
        if expected_type is not None and not isinstance(
            variables[name],
            expected_type,
        ):
            raise ValidationError(
                f"Prompt variable {name} must have type {expected}"
            )


def _combine_prompt(system_text: str, user_text: str) -> str:
    if system_text and user_text:
        return f"{system_text.strip()}\n\n{user_text.strip()}\n"
    return (system_text or user_text).strip() + "\n"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )


def _new_render_id(rendered_at: str) -> str:
    timestamp = rendered_at.replace("-", "").replace(":", "").replace("+", "")
    return f"render_{timestamp}_{uuid4().hex[:8]}"
