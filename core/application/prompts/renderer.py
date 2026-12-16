"""Substitute declared variables into prompt text and report invalid inputs."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from core.domain.prompts import (
    PromptIntegrityError,
    PromptRenderError,
    PromptStage,
    PromptTemplateRevision,
    PromptValidationResult,
    PromptVariableDefinition,
    combine_prompt_sections,
)
from core.domain.prompts.models import validate_variable_value


_VARIABLE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def validate_template(
    revision: PromptTemplateRevision,
) -> PromptValidationResult:
    return validate_template_parts(
        stage=revision.stage,
        system_template=revision.system_template,
        user_template=revision.user_template,
        variable_schema=revision.variable_schema,
    )


def validate_template_parts(
    *,
    stage: PromptStage,
    system_template: str,
    user_template: str,
    variable_schema: Mapping[str, PromptVariableDefinition],
) -> PromptValidationResult:
    errors: list[str] = []
    references: list[str] = []
    for label, template in (
        ("system_template", system_template),
        ("user_template", user_template),
    ):
        if not isinstance(template, str):
            errors.append(f"{label} must be a string")
            continue
        found, syntax_errors = _parse_template(template, label)
        references.extend(found)
        errors.extend(syntax_errors)

    referenced = tuple(sorted(set(references)))
    schema_names = set(variable_schema)
    unknown = sorted(set(referenced) - schema_names)
    if unknown:
        errors.append(
            "template references variables absent from schema: "
            + ", ".join(unknown)
        )

    warnings: list[str] = []
    unused = sorted(schema_names - set(referenced))
    if unused:
        warnings.append(
            "schema variables are not referenced by template: "
            + ", ".join(unused)
        )

    if not combine_prompt_sections(system_template, user_template).strip():
        errors.append("template must produce a non-empty prompt")

    return PromptValidationResult(
        valid=not errors,
        stage=PromptStage(stage),
        referenced_variables=referenced,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )


def render_template(
    revision: PromptTemplateRevision,
    variables: Mapping[str, Any],
) -> tuple[str, str, dict[str, Any]]:
    validation = validate_template(revision)
    if not validation.valid:
        raise PromptRenderError("; ".join(validation.errors))
    if not isinstance(variables, Mapping):
        raise PromptRenderError("prompt variables must be an object")

    provided = dict(variables)
    unknown = sorted(set(provided) - set(revision.variable_schema))
    if unknown:
        raise PromptRenderError(
            "unknown prompt variables: " + ", ".join(unknown)
        )

    resolved: dict[str, Any] = {}
    for name, definition in revision.variable_schema.items():
        if name in provided:
            value = provided[name]
        elif definition.has_default:
            value = definition.default
        elif definition.required:
            raise PromptRenderError(
                f"required prompt variable is missing: {name}"
            )
        else:
            value = ""
        try:
            validate_variable_value(definition, value)
        except (PromptIntegrityError, TypeError, ValueError) as exc:
            raise PromptRenderError(str(exc)) from exc
        resolved[name] = value

    try:
        json.dumps(
            resolved,
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise PromptRenderError(
            f"prompt variables must be JSON serializable: {exc}"
        ) from exc

    rendered_values = {
        name: _format_variable(value)
        for name, value in resolved.items()
    }
    system_text = _render_text(
        revision.system_template,
        rendered_values,
    ).rstrip()
    user_text = _render_text(
        revision.user_template,
        rendered_values,
    ).rstrip()
    combined = combine_prompt_sections(system_text, user_text)
    if not combined.strip():
        raise PromptRenderError("rendered prompt must not be empty")
    if "{{" in combined or "}}" in combined:
        raise PromptRenderError(
            "rendered prompt contains an unresolved placeholder"
        )
    return system_text, user_text, resolved


def _parse_template(
    template: str,
    label: str,
) -> tuple[list[str], list[str]]:
    variables: list[str] = []
    errors: list[str] = []
    position = 0
    while position < len(template):
        opening = template.find("{{", position)
        closing = template.find("}}", position)
        if closing != -1 and (opening == -1 or closing < opening):
            errors.append(f"{label} contains an unmatched closing delimiter")
            position = closing + 2
            continue
        if opening == -1:
            break
        end = template.find("}}", opening + 2)
        if end == -1:
            errors.append(f"{label} contains an unclosed placeholder")
            break
        expression = template[opening + 2 : end].strip()
        if not _VARIABLE_NAME_RE.fullmatch(expression):
            errors.append(
                f"{label} contains an invalid placeholder: "
                f"{{{{ {expression} }}}}"
            )
        else:
            variables.append(expression)
        position = end + 2
    return variables, errors


def _render_text(template: str, values: Mapping[str, str]) -> str:
    return _PLACEHOLDER_RE.sub(
        lambda match: values[match.group(1)],
        template,
    )


def _format_variable(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
