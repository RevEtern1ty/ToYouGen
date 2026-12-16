"""Represent generation stages, template versions and prompt variables."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

from core.domain.prompts.errors import (
    PromptIntegrityError,
    UnsupportedPromptSchemaError,
)


PROMPT_SCHEMA_VERSION = 1
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_TOPIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class PromptStage(str, Enum):
    OUTLINE = "outline"
    SCENE_PLAN = "scene_plan"
    SCENE_SCRIPT = "scene_script"
    FINAL_SCRIPT_REWRITE = "final_script_rewrite"
    VALIDATION = "validation"
    FACT_CHECK = "fact_check"
    IMAGE_PROMPT = "image_prompt"
    METADATA = "metadata"
    THUMBNAIL = "thumbnail"


class PromptScope(str, Enum):
    DEFAULT = "default"
    GLOBAL = "global"
    TOPIC = "topic"


class PromptVariableType(str, Enum):
    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"


@dataclass(frozen=True)
class PromptVariableDefinition:
    name: str
    type: PromptVariableType = PromptVariableType.STRING
    required: bool = True
    description: str = ""
    default: Any = None
    has_default: bool = False

    def __post_init__(self) -> None:
        _validate_variable_name(self.name)
        object.__setattr__(self, "type", PromptVariableType(self.type))
        if not isinstance(self.required, bool):
            raise TypeError("required must be a boolean")
        if not isinstance(self.description, str):
            raise TypeError("description must be a string")
        if not isinstance(self.has_default, bool):
            raise TypeError("has_default must be a boolean")
        if self.has_default:
            _validate_variable_value(self.name, self.type, self.default)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "type": self.type.value,
            "required": self.required,
            "description": self.description,
        }
        if self.has_default:
            data["default"] = self.default
        return data

    @classmethod
    def from_dict(
        cls,
        name: str,
        data: Mapping[str, Any],
    ) -> "PromptVariableDefinition":
        if not isinstance(data, Mapping):
            raise PromptIntegrityError(
                f"prompt variable definition must be an object: {name}"
            )
        _reject_unknown_fields(
            data,
            {"type", "required", "description", "default"},
            f"prompt variable {name}",
        )
        return cls(
            name=name,
            type=PromptVariableType(_as_str(data.get("type", "string"))),
            required=_as_bool(data.get("required", True)),
            description=_as_str(data.get("description", "")),
            default=data.get("default"),
            has_default="default" in data,
        )


@dataclass(frozen=True)
class PromptTemplateRevision:
    prompt_revision_id: str
    stage: PromptStage
    scope: PromptScope
    topic_id: str | None
    parent_revision_id: str | None
    created_at: str
    name: str
    description: str
    system_template: str
    user_template: str
    variable_schema: dict[str, PromptVariableDefinition]
    content_sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = PROMPT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))
        object.__setattr__(self, "scope", PromptScope(self.scope))
        object.__setattr__(
            self,
            "variable_schema",
            _coerce_variable_schema(self.variable_schema),
        )
        _validate_schema_version(self.schema_version)
        _validate_storage_id(self.prompt_revision_id, "prompt_revision_id")
        if self.parent_revision_id is not None:
            _validate_storage_id(
                self.parent_revision_id,
                "parent_revision_id",
            )
        _validate_scope_topic(self.scope, self.topic_id)
        _validate_utc_timestamp(self.created_at, "created_at")
        _require_non_empty_string(self.name, "name")
        _require_string(self.description, "description")
        _require_string(self.system_template, "system_template")
        _require_string(self.user_template, "user_template")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")
        _validate_sha256(self.content_sha256, "content_sha256")
        expected_hash = calculate_template_sha256(
            stage=self.stage,
            scope=self.scope,
            topic_id=self.topic_id,
            name=self.name,
            description=self.description,
            system_template=self.system_template,
            user_template=self.user_template,
            variable_schema=self.variable_schema,
        )
        if expected_hash != self.content_sha256:
            raise PromptIntegrityError(
                "prompt template content hash does not match record"
            )

    @property
    def revision_id(self) -> str:
        return self.prompt_revision_id

    @property
    def variables_schema(self) -> dict[str, PromptVariableDefinition]:
        return dict(self.variable_schema)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "prompt_revision_id": self.prompt_revision_id,
            "stage": self.stage.value,
            "scope": self.scope.value,
            "topic_id": self.topic_id,
            "parent_revision_id": self.parent_revision_id,
            "created_at": self.created_at,
            "name": self.name,
            "description": self.description,
            "system_template": self.system_template,
            "user_template": self.user_template,
            "variable_schema": {
                name: definition.to_dict()
                for name, definition in sorted(self.variable_schema.items())
            },
            "content_sha256": self.content_sha256,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PromptTemplateRevision":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "prompt_revision_id",
                "stage",
                "scope",
                "topic_id",
                "parent_revision_id",
                "created_at",
                "name",
                "description",
                "system_template",
                "user_template",
                "variable_schema",
                "content_sha256",
                "metadata",
            },
            "prompt template revision",
        )
        _validate_schema_version(data.get("schema_version"))
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            prompt_revision_id=_as_str(data.get("prompt_revision_id")),
            stage=PromptStage(_as_str(data.get("stage"))),
            scope=PromptScope(_as_str(data.get("scope"))),
            topic_id=_as_optional_str(data.get("topic_id")),
            parent_revision_id=_as_optional_str(
                data.get("parent_revision_id")
            ),
            created_at=_as_str(data.get("created_at")),
            name=_as_str(data.get("name")),
            description=_as_str(data.get("description")),
            system_template=_as_str(data.get("system_template")),
            user_template=_as_str(data.get("user_template")),
            variable_schema=_as_mapping(
                data.get("variable_schema"),
                "variable_schema",
            ),
            content_sha256=_as_str(data.get("content_sha256")),
            metadata=dict(_as_mapping(data.get("metadata", {}), "metadata")),
        )


@dataclass(frozen=True)
class PromptTemplateSelection:
    stage: PromptStage
    scope: PromptScope
    prompt_revision_id: str
    selected_at: str
    topic_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = PROMPT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))
        object.__setattr__(self, "scope", PromptScope(self.scope))
        _validate_schema_version(self.schema_version)
        _validate_storage_id(self.prompt_revision_id, "prompt_revision_id")
        _validate_scope_topic(self.scope, self.topic_id)
        if self.scope == PromptScope.DEFAULT:
            raise PromptIntegrityError("default templates do not use selections")
        _validate_utc_timestamp(self.selected_at, "selected_at")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "stage": self.stage.value,
            "scope": self.scope.value,
            "topic_id": self.topic_id,
            "prompt_revision_id": self.prompt_revision_id,
            "selected_at": self.selected_at,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PromptTemplateSelection":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "stage",
                "scope",
                "topic_id",
                "prompt_revision_id",
                "selected_at",
                "metadata",
            },
            "prompt template selection",
        )
        _validate_schema_version(data.get("schema_version"))
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            stage=PromptStage(_as_str(data.get("stage"))),
            scope=PromptScope(_as_str(data.get("scope"))),
            topic_id=_as_optional_str(data.get("topic_id")),
            prompt_revision_id=_as_str(data.get("prompt_revision_id")),
            selected_at=_as_str(data.get("selected_at")),
            metadata=dict(_as_mapping(data.get("metadata", {}), "metadata")),
        )


@dataclass(frozen=True)
class RenderedPrompt:
    rendered_prompt_id: str
    prompt_revision_id: str
    topic_id: str
    stage: PromptStage
    rendered_at: str
    system_text: str
    user_text: str
    variables: dict[str, Any]
    content_sha256: str
    generation_run_id: str
    provider: str | None = None
    model: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = PROMPT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))
        _validate_schema_version(self.schema_version)
        _validate_storage_id(
            self.rendered_prompt_id,
            "rendered_prompt_id",
        )
        _validate_storage_id(self.prompt_revision_id, "prompt_revision_id")
        _validate_topic_id(self.topic_id)
        _validate_utc_timestamp(self.rendered_at, "rendered_at")
        _require_string(self.system_text, "system_text")
        _require_string(self.user_text, "user_text")
        if not isinstance(self.variables, dict):
            raise TypeError("variables must be a mapping")
        _require_non_empty_string(
            self.generation_run_id,
            "generation_run_id",
        )
        _validate_storage_id(
            self.generation_run_id,
            "generation_run_id",
        )
        _validate_optional_string(self.provider, "provider")
        _validate_optional_string(self.model, "model")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")
        if not self.combined_text.strip():
            raise PromptIntegrityError("rendered prompt must not be empty")
        _validate_sha256(self.content_sha256, "content_sha256")
        if calculate_rendered_prompt_sha256(
            self.system_text,
            self.user_text,
        ) != self.content_sha256:
            raise PromptIntegrityError(
                "rendered prompt content hash does not match record"
            )

    @property
    def render_id(self) -> str:
        return self.rendered_prompt_id

    @property
    def combined_text(self) -> str:
        return combine_prompt_sections(self.system_text, self.user_text)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "rendered_prompt_id": self.rendered_prompt_id,
            "prompt_revision_id": self.prompt_revision_id,
            "topic_id": self.topic_id,
            "stage": self.stage.value,
            "rendered_at": self.rendered_at,
            "system_text": self.system_text,
            "user_text": self.user_text,
            "variables": dict(self.variables),
            "content_sha256": self.content_sha256,
            "generation_run_id": self.generation_run_id,
            "provider": self.provider,
            "model": self.model,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "RenderedPrompt":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "rendered_prompt_id",
                "prompt_revision_id",
                "topic_id",
                "stage",
                "rendered_at",
                "system_text",
                "user_text",
                "variables",
                "content_sha256",
                "generation_run_id",
                "provider",
                "model",
                "metadata",
            },
            "rendered prompt",
        )
        _validate_schema_version(data.get("schema_version"))
        return cls(
            schema_version=_as_int(data.get("schema_version")),
            rendered_prompt_id=_as_str(data.get("rendered_prompt_id")),
            prompt_revision_id=_as_str(data.get("prompt_revision_id")),
            topic_id=_as_str(data.get("topic_id")),
            stage=PromptStage(_as_str(data.get("stage"))),
            rendered_at=_as_str(data.get("rendered_at")),
            system_text=_as_str(data.get("system_text")),
            user_text=_as_str(data.get("user_text")),
            variables=dict(_as_mapping(data.get("variables"), "variables")),
            content_sha256=_as_str(data.get("content_sha256")),
            generation_run_id=_as_str(data.get("generation_run_id")),
            provider=_as_optional_str(data.get("provider")),
            model=_as_optional_str(data.get("model")),
            metadata=dict(_as_mapping(data.get("metadata", {}), "metadata")),
        )


@dataclass(frozen=True)
class PromptValidationResult:
    valid: bool
    stage: PromptStage
    referenced_variables: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "stage": self.stage.value,
            "referenced_variables": list(self.referenced_variables),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


def calculate_template_sha256(
    *,
    stage: PromptStage,
    scope: PromptScope,
    topic_id: str | None,
    name: str,
    description: str,
    system_template: str,
    user_template: str,
    variable_schema: Mapping[str, PromptVariableDefinition | Mapping[str, Any]],
) -> str:
    schema = _coerce_variable_schema(variable_schema)
    payload = {
        "stage": PromptStage(stage).value,
        "scope": PromptScope(scope).value,
        "topic_id": topic_id,
        "name": name,
        "description": description,
        "system_template": system_template,
        "user_template": user_template,
        "variable_schema": {
            key: value.to_dict() for key, value in sorted(schema.items())
        },
    }
    return _sha256_json(payload)


def calculate_rendered_prompt_sha256(
    system_text: str,
    user_text: str,
) -> str:
    return _sha256_json(
        {
            "system_text": system_text,
            "user_text": user_text,
        }
    )


def combine_prompt_sections(system_text: str, user_text: str) -> str:
    system = system_text.rstrip()
    user = user_text.rstrip()
    if system and user:
        return f"{system}\n\n{user}"
    return system or user


def validate_variable_value(
    definition: PromptVariableDefinition,
    value: Any,
) -> None:
    _validate_variable_value(definition.name, definition.type, value)


def _coerce_variable_schema(
    value: Mapping[str, PromptVariableDefinition | Mapping[str, Any]],
) -> dict[str, PromptVariableDefinition]:
    if not isinstance(value, Mapping):
        raise TypeError("variable_schema must be a mapping")
    result: dict[str, PromptVariableDefinition] = {}
    for name, definition in value.items():
        _validate_variable_name(name)
        result[name] = (
            definition
            if isinstance(definition, PromptVariableDefinition)
            else PromptVariableDefinition.from_dict(name, definition)
        )
    return result


def _validate_variable_value(
    name: str,
    variable_type: PromptVariableType,
    value: Any,
) -> None:
    valid = {
        PromptVariableType.STRING: isinstance(value, str),
        PromptVariableType.INTEGER: isinstance(value, int)
        and not isinstance(value, bool),
        PromptVariableType.NUMBER: isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value),
        PromptVariableType.BOOLEAN: isinstance(value, bool),
        PromptVariableType.OBJECT: isinstance(value, Mapping),
        PromptVariableType.ARRAY: isinstance(value, (list, tuple)),
    }[PromptVariableType(variable_type)]
    if not valid:
        raise PromptIntegrityError(
            f"prompt variable {name} must have type "
            f"{PromptVariableType(variable_type).value}"
        )


def _sha256_json(value: Any) -> str:
    try:
        payload = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise PromptIntegrityError(
            f"prompt record must be JSON serializable: {exc}"
        ) from exc
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _validate_scope_topic(
    scope: PromptScope,
    topic_id: str | None,
) -> None:
    if scope == PromptScope.TOPIC:
        if topic_id is None:
            raise PromptIntegrityError(
                "topic scope requires topic_id"
            )
        _validate_topic_id(topic_id)
    elif topic_id is not None:
        raise PromptIntegrityError(
            f"{scope.value} scope must not define topic_id"
        )


def _validate_schema_version(value: Any) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise UnsupportedPromptSchemaError(
            "schema_version must be an integer"
        )
    if value != PROMPT_SCHEMA_VERSION:
        raise UnsupportedPromptSchemaError(
            f"unsupported prompt schema_version: {value}"
        )


def _validate_storage_id(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.fullmatch(value):
        raise PromptIntegrityError(f"{field_name} is not storage-safe")
    return value


def _validate_topic_id(value: Any) -> str:
    if not isinstance(value, str) or not _TOPIC_ID_RE.fullmatch(value):
        raise PromptIntegrityError("topic_id is not storage-safe")
    return value


def _validate_variable_name(value: Any) -> str:
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value)
    ):
        raise PromptIntegrityError(
            f"invalid prompt variable name: {value}"
        )
    return value


def _validate_sha256(value: Any, field_name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise PromptIntegrityError(
            f"{field_name} must be a lowercase SHA-256"
        )


def _validate_utc_timestamp(value: Any, field_name: str) -> None:
    _require_non_empty_string(value, field_name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PromptIntegrityError(
            f"{field_name} must be an ISO-8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(
        parsed
    ):
        raise PromptIntegrityError(f"{field_name} must use UTC")


def _validate_optional_string(value: Any, field_name: str) -> None:
    if value is not None and (not isinstance(value, str) or not value):
        raise PromptIntegrityError(
            f"{field_name} must be a non-empty string or null"
        )


def _require_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")


def _require_non_empty_string(value: Any, field_name: str) -> None:
    _require_string(value, field_name)
    if not value:
        raise ValueError(f"{field_name} must be a non-empty string")


def _reject_unknown_fields(
    data: Mapping[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    if not isinstance(data, Mapping):
        raise PromptIntegrityError(f"{label} must be an object")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise PromptIntegrityError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )


def _as_str(value: Any) -> str:
    if not isinstance(value, str):
        raise PromptIntegrityError("expected string")
    return value


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return _as_str(value)


def _as_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PromptIntegrityError("expected integer")
    return value


def _as_bool(value: Any) -> bool:
    if not isinstance(value, bool):
        raise PromptIntegrityError("expected boolean")
    return value


def _as_mapping(value: Any, field_name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PromptIntegrityError(f"{field_name} must be an object")
    return value
