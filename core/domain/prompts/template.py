from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


SCHEMA_VERSION = 1


class PromptStage(str, Enum):
    OUTLINE = "outline"
    SCENES = "scenes"
    SCENE_SCRIPT = "scene_script"
    ASSEMBLY = "assembly"
    VALIDATION = "validation"
    FACT_CHECK = "fact_check"


@dataclass(frozen=True)
class PromptTemplateRevision:
    revision_id: str
    stage: PromptStage
    created_at: str
    system_template: str
    user_template: str
    content_sha256: str
    variables_schema: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))
        _require_non_empty_string(self.revision_id, "revision_id")
        _require_non_empty_string(self.created_at, "created_at")
        _require_string(self.system_template, "system_template")
        _require_string(self.user_template, "user_template")
        _require_non_empty_string(self.content_sha256, "content_sha256")
        if not isinstance(self.variables_schema, dict):
            raise TypeError("variables_schema must be a mapping")
        if not isinstance(self.metadata, dict):
            raise TypeError("metadata must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "revision_id": self.revision_id,
            "stage": self.stage.value,
            "created_at": self.created_at,
            "system_template": self.system_template,
            "user_template": self.user_template,
            "variables_schema": dict(self.variables_schema),
            "content_sha256": self.content_sha256,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PromptTemplateRevision":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "revision_id",
                "stage",
                "created_at",
                "system_template",
                "user_template",
                "variables_schema",
                "content_sha256",
                "metadata",
            },
            "prompt template revision",
        )
        return cls(
            schema_version=_as_int(data.get("schema_version"), default=SCHEMA_VERSION),
            revision_id=_as_str(data.get("revision_id")),
            stage=PromptStage(_as_str(data.get("stage"))),
            created_at=_as_str(data.get("created_at")),
            system_template=_as_str(data.get("system_template")),
            user_template=_as_str(data.get("user_template")),
            variables_schema=_as_dict(data.get("variables_schema"), default={}),
            content_sha256=_as_str(data.get("content_sha256")),
            metadata=_as_dict(data.get("metadata"), default={}),
        )


@dataclass(frozen=True)
class RenderedPrompt:
    render_id: str
    stage: PromptStage
    template_revision_id: str
    rendered_at: str
    rendered_system: str
    rendered_user: str
    combined_text: str
    variables: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "stage", PromptStage(self.stage))
        _require_non_empty_string(self.render_id, "render_id")
        _require_non_empty_string(self.template_revision_id, "template_revision_id")
        _require_non_empty_string(self.rendered_at, "rendered_at")
        _require_string(self.rendered_system, "rendered_system")
        _require_string(self.rendered_user, "rendered_user")
        _require_string(self.combined_text, "combined_text")
        if not isinstance(self.variables, dict):
            raise TypeError("variables must be a mapping")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "render_id": self.render_id,
            "stage": self.stage.value,
            "template_revision_id": self.template_revision_id,
            "rendered_at": self.rendered_at,
            "rendered_system": self.rendered_system,
            "rendered_user": self.rendered_user,
            "combined_text": self.combined_text,
            "variables": dict(self.variables),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RenderedPrompt":
        _reject_unknown_fields(
            data,
            {
                "schema_version",
                "render_id",
                "stage",
                "template_revision_id",
                "rendered_at",
                "rendered_system",
                "rendered_user",
                "combined_text",
                "variables",
            },
            "rendered prompt",
        )
        return cls(
            schema_version=_as_int(data.get("schema_version"), default=SCHEMA_VERSION),
            render_id=_as_str(data.get("render_id")),
            stage=PromptStage(_as_str(data.get("stage"))),
            template_revision_id=_as_str(data.get("template_revision_id")),
            rendered_at=_as_str(data.get("rendered_at")),
            rendered_system=_as_str(data.get("rendered_system")),
            rendered_user=_as_str(data.get("rendered_user")),
            combined_text=_as_str(data.get("combined_text")),
            variables=_as_dict(data.get("variables"), default={}),
        )


def calculate_template_sha256(
    *,
    system_template: str,
    user_template: str,
    variables_schema: dict[str, Any] | None = None,
) -> str:
    payload = json.dumps(
        {
            "system_template": system_template,
            "user_template": user_template,
            "variables_schema": variables_schema or {},
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _as_str(value: Any) -> str:
    if not isinstance(value, str):
        raise TypeError("expected string")
    return value


def _as_int(value: Any, *, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("expected integer")
    return value


def _as_dict(value: Any, *, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if value is None and default is not None:
        return dict(default)
    if not isinstance(value, dict):
        raise TypeError("expected object")
    return value


def _require_string(value: str, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")


def _require_non_empty_string(value: str, field_name: str) -> None:
    _require_string(value, field_name)
    if not value:
        raise ValueError(f"{field_name} must be a non-empty string")


def _reject_unknown_fields(
    data: dict[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValueError(f"unknown {label} fields: {', '.join(unknown)}")
