from __future__ import annotations

import json
from pathlib import Path

from core.application.prompts.prompt_render_service import PromptRenderService
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.prompt_store import PromptTemplateStore


def handle_prompt(args) -> int:
    store = PromptTemplateStore(OUTPUT_DIR)
    template_service = PromptTemplateService(store)

    if args.prompt_cmd == "list":
        active = []
        for stage in PromptStage:
            pointer = store.current_pointer_path(args.topic, stage)
            if pointer.is_file():
                active.append(template_service.get_current_template(args.topic, stage).to_dict())
        _print_json({"topic": args.topic, "active": active})
        return 0

    if args.prompt_cmd in {"save", "set"}:
        payload = _read_json_file(args.file)
        revision = template_service.save_template(
            args.topic,
            PromptStage(args.stage),
            system_template=str(payload.get("system_template", "")),
            user_template=str(payload.get("user_template", "")),
            variables_schema=_optional_mapping(payload.get("variables_schema")),
            metadata=_optional_mapping(payload.get("metadata")),
            activate=not args.no_activate,
        )
        _print_json(revision.to_dict())
        return 0

    if args.prompt_cmd == "get":
        revision = template_service.get_current_template(
            args.topic,
            PromptStage(args.stage),
        )
        _print_json(revision.to_dict())
        return 0

    if args.prompt_cmd == "history":
        revisions = template_service.list_revisions(args.topic, PromptStage(args.stage))
        _print_json({"revisions": [revision.to_dict() for revision in revisions]})
        return 0

    if args.prompt_cmd == "activate":
        revision = template_service.activate_template(
            args.topic,
            PromptStage(args.stage),
            args.revision,
        )
        _print_json(revision.to_dict())
        return 0

    if args.prompt_cmd == "validate":
        _print_json(template_service.validate_template(args.topic, PromptStage(args.stage)))
        return 0

    if args.prompt_cmd == "diff":
        _print_json(
            template_service.diff_templates(
                args.topic,
                PromptStage(args.stage),
                args.from_revision,
                args.to_revision,
            )
        )
        return 0

    if args.prompt_cmd == "reset":
        _print_json(template_service.reset_template(args.topic, PromptStage(args.stage)))
        return 0

    if args.prompt_cmd == "restore":
        revision = template_service.restore_template(
            args.topic,
            PromptStage(args.stage),
            args.revision,
        )
        _print_json(revision.to_dict())
        return 0

    if args.prompt_cmd == "render":
        variables = _read_json_file(args.vars_file) if args.vars_file else {}
        rendered = PromptRenderService(store).render(
            args.topic,
            PromptStage(args.stage),
            variables,
        )
        _print_json(rendered.to_dict())
        return 0

    return 2


def _read_json_file(path_value: str) -> dict:
    path = Path(path_value)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"JSON file must contain an object: {path}")
    return data


def _optional_mapping(value: object) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("prompt template metadata fields must be objects")
    return value


def _print_json(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))
