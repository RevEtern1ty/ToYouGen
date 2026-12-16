"""Inspect, render and activate versioned prompt templates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.application.prompts import (
    PromptHistoryService,
    PromptRenderService,
    PromptTemplateService,
)
from core.domain.prompts import PromptScope, PromptStage
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from exceptions.validation import ValidationError


_MVP_STAGES = {
    PromptStage.OUTLINE,
    PromptStage.SCENE_PLAN,
    PromptStage.SCENE_SCRIPT,
}
_TEMPLATE_FILE_FIELDS = {
    "name",
    "description",
    "system_template",
    "user_template",
    "variable_schema",
    "metadata",
    "parent_revision_id",
}


def handle_prompt(args) -> int:
    template_service, render_service, history_service = _services()
    command = {"activate": "select", "diff": "compare", "set": "save"}.get(args.prompt_cmd, args.prompt_cmd)

    if command == "list-stages":
        _print_json(
            {
                "stages": [
                    {
                        "stage": stage.value,
                        "mvp": stage in _MVP_STAGES,
                        "default_available": stage in _MVP_STAGES,
                    }
                    for stage in PromptStage
                ]
            }
        )
        return 0

    if command == "list":
        _print_json({"templates": [
            template_service.get_active_template(args.topic, stage).to_dict()
            for stage in sorted(_MVP_STAGES, key=lambda value: value.value)
        ]})
        return 0
    stage = PromptStage(args.stage)
    if command == "validate":
        revision = template_service.get_active_template(args.topic, stage)
        result = template_service.validate_template(revision)
        _print_json(result.to_dict())
        return 0 if result.valid else 2
    if command == "get":
        revision = template_service.get_active_template(args.topic, stage)
        _print_json(
            {
                "active_template": revision.to_dict(),
                "validation": template_service.validate_template(
                    revision
                ).to_dict(),
            }
        )
        return 0

    if command == "render":
        variables = _read_json_object(Path(args.variables)) if args.variables else {}
        rendered = render_service.render_preview(
            args.topic,
            stage,
            variables,
            provider=args.provider,
            model=args.model,
        )
        _print_json(
            {
                "rendered_prompt": rendered.to_dict(),
                "combined_text": rendered.combined_text,
            }
        )
        return 0

    if command == "save":
        scope, topic_id = _scope_and_topic(args)
        template_data = _read_template_file(Path(args.file))
        revision = template_service.create_template_revision(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
            name=_required_string(template_data, "name"),
            description=_optional_string(
                template_data,
                "description",
            ),
            system_template=_required_template_string(
                template_data,
                "system_template",
            ),
            user_template=_required_template_string(
                template_data,
                "user_template",
            ),
            variable_schema=_required_mapping(
                template_data,
                "variable_schema",
            ),
            parent_revision_id=_optional_nullable_string(
                template_data,
                "parent_revision_id",
            ),
            metadata=dict(
                _optional_mapping(template_data, "metadata")
            ),
        )
        selected = None
        if args.select:
            selected = template_service.select_template_revision(
                stage=stage,
                scope=scope,
                topic_id=topic_id,
                prompt_revision_id=revision.prompt_revision_id,
                metadata={"source": "cli"},
            )
        _print_json(
            {
                "revision": revision.to_dict(),
                "selection": (
                    selected.to_dict() if selected is not None else None
                ),
            }
        )
        return 0

    if command == "history":
        scope, topic_id = _scope_and_topic(args)
        revisions = history_service.list_template_revisions(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
        )
        active = (
            template_service.get_active_template(topic_id, stage)
            if topic_id is not None
            else _get_global_active(template_service, stage)
        )
        _print_json(
            {
                "stage": stage.value,
                "scope": scope.value,
                "topic_id": topic_id,
                "active_prompt_revision_id": active.prompt_revision_id,
                "revisions": [
                    revision.to_dict() for revision in revisions
                ],
            }
        )
        return 0

    if command == "compare":
        compared = history_service.compare_template_revisions(
            stage=stage,
            topic_id=args.topic,
            left_revision_id=args.left,
            right_revision_id=args.right,
        )
        _print_json(compared.to_dict())
        return 0

    if command == "restore":
        scope, topic_id = _scope_and_topic(args)
        restored = history_service.restore_template_revision(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
            prompt_revision_id=args.revision,
            restored_by="cli",
        )
        _print_json(
            {
                "restored_revision": restored.to_dict(),
                "active_prompt_revision_id": (
                    restored.prompt_revision_id
                ),
            }
        )
        return 0

    if command == "select":
        scope, topic_id = _scope_and_topic(args)
        selection = template_service.select_template_revision(
            stage=stage,
            scope=scope,
            topic_id=topic_id,
            prompt_revision_id=args.revision,
            metadata={"source": "cli"},
        )
        _print_json({"selection": selection.to_dict()})
        return 0

    if command == "reset":
        active = template_service.reset_topic_override(
            args.topic,
            stage,
        )
        _print_json(
            {
                "topic_id": args.topic,
                "stage": stage.value,
                "active_template": active.to_dict(),
            }
        )
        return 0

    raise ValidationError(f"Unknown prompt command: {command}")


def _services() -> tuple[
    PromptTemplateService,
    PromptRenderService,
    PromptHistoryService,
]:
    store = PromptTemplateStore(data_dir=DATA_DIR, output_dir=OUTPUT_DIR)
    template_service = PromptTemplateService(store)
    return (
        template_service,
        PromptRenderService(template_service),
        PromptHistoryService(template_service),
    )


def _scope_and_topic(args) -> tuple[PromptScope, str | None]:
    scope = PromptScope(args.scope)
    topic_id = getattr(args, "topic", None)
    if scope == PromptScope.TOPIC:
        if not topic_id:
            raise ValidationError("topic scope requires a topic argument")
        return scope, topic_id
    if scope == PromptScope.GLOBAL:
        if topic_id:
            raise ValidationError(
                "global scope does not accept a topic argument"
            )
        return scope, None
    raise ValidationError("default prompt templates are read-only")


def _get_global_active(
    template_service: PromptTemplateService,
    stage: PromptStage,
):
    selection = template_service.store.load_selection(
        PromptScope.GLOBAL,
        stage,
    )
    if selection is None:
        return template_service.get_default_template(stage)
    return template_service.store.load_revision(
        PromptScope.GLOBAL,
        stage,
        selection.prompt_revision_id,
    )


def _read_template_file(path: Path) -> dict[str, Any]:
    data = _read_json_object(path)
    if "variables_schema" in data and "variable_schema" not in data:
        data["variable_schema"] = data.pop("variables_schema")
        data.setdefault("name", path.stem)
    unknown = sorted(set(data) - _TEMPLATE_FILE_FIELDS)
    if unknown:
        raise ValidationError(
            "unknown prompt template file fields: "
            + ", ".join(unknown)
        )
    return data


def _read_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ValidationError(f"JSON file not found: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValidationError(f"JSON file must contain an object: {path}")
    return value


def _required_string(data: dict[str, Any], field_name: str) -> str:
    value = data.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")
    return value


def _required_template_string(
    data: dict[str, Any],
    field_name: str,
) -> str:
    value = data.get(field_name)
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _optional_string(data: dict[str, Any], field_name: str) -> str:
    value = data.get(field_name, "")
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _optional_nullable_string(
    data: dict[str, Any],
    field_name: str,
) -> str | None:
    value = data.get(field_name)
    if value is not None and (
        not isinstance(value, str) or not value.strip()
    ):
        raise ValidationError(
            f"{field_name} must be a non-empty string or null"
        )
    return value


def _required_mapping(
    data: dict[str, Any],
    field_name: str,
) -> dict[str, Any]:
    value = data.get(field_name)
    if not isinstance(value, dict):
        raise ValidationError(f"{field_name} must be an object")
    return value


def _optional_mapping(
    data: dict[str, Any],
    field_name: str,
) -> dict[str, Any]:
    value = data.get(field_name, {})
    if not isinstance(value, dict):
        raise ValidationError(f"{field_name} must be an object")
    return value


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2))
