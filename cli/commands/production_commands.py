"""Inspect production readiness, plan rendering and export completed work."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from core.application.production import ProductionCommand, ProductionCommandService
from exceptions.validation import ValidationError


def handle_production(
    args,
    *,
    service: ProductionCommandService | None = None,
    writer: Callable[[str], Any] = print,
) -> int:
    application = service or ProductionCommandService()
    if args.production_cmd == "inspect":
        name = "project.snapshot"
        payload = {}
    elif args.production_cmd == "readiness":
        name = "export.readiness"
        payload = {}
    elif args.production_cmd == "render-plan":
        name = "render.plan"
        payload = _json_object(args.request_json, "--request-json")
    else:
        name = "export.create"
        payload = {"export_id": args.export_id}
        if args.quality_override_json is not None:
            payload["quality_override"] = _json_object(
                args.quality_override_json,
                "--quality-override-json",
            )
    result = application.execute(
        ProductionCommand(
            name=name,
            topic_id=args.topic,
            payload=payload,
        )
    )
    writer(json.dumps(result.payload, indent=2, sort_keys=True))
    return 0


def _json_object(value: str, label: str) -> dict[str, Any]:
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} must contain valid JSON") from exc
    if not isinstance(parsed, dict):
        raise ValidationError(f"{label} must contain a JSON object")
    return parsed
