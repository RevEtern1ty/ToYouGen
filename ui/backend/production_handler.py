"""Map production API requests to the shared command service."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.application.production import ProductionCommand, ProductionCommandService
from exceptions.validation import ValidationError


PRODUCTION_ACTIONS = frozenset(
    {
        "production_snapshot",
        "regenerate_outline",
        "generate_scenes",
        "regenerate_scene",
        "regenerate_scene_script",
        "assemble_job",
        "validate_job",
        "fact_check_job",
        "content_quality_job",
        "render",
        "render_plan",
        "render_start",
        "render_cancel",
        "render_job_log",
        "export_readiness",
        "exports",
        "export_create",
        "export",
    }
)


class ProductionHandler:
    """Translate workspace HTTP actions into canonical application commands."""

    def __init__(self, service: ProductionCommandService) -> None:
        self.service = service

    def execute(
        self,
        action: str,
        *,
        topic_id: str,
        params: dict[str, str],
        body_loader: Callable[[], dict[str, Any]],
    ) -> tuple[dict[str, Any], int]:
        if action not in PRODUCTION_ACTIONS:
            raise ValidationError(f"unsupported production HTTP action: {action}")
        name, payload = self._translate(
            action,
            params=params,
            body_loader=body_loader,
        )
        result = self.service.execute(
            ProductionCommand(
                name=name,
                topic_id=topic_id,
                payload=payload,
            )
        )
        return dict(result.payload), result.http_status

    @staticmethod
    def _translate(
        action: str,
        *,
        params: dict[str, str],
        body_loader: Callable[[], dict[str, Any]],
    ) -> tuple[str, dict[str, Any]]:
        direct = {
            "production_snapshot": "project.snapshot",
            "render": "render.workspace",
            "export_readiness": "export.readiness",
            "exports": "export.list",
        }
        if action in direct:
            return direct[action], {}
        if action in {"render_plan", "render_start"}:
            return (
                "render.plan" if action == "render_plan" else "render.start",
                _object(body_loader(), "render request"),
            )
        if action in {"render_cancel", "render_job_log"}:
            if action == "render_cancel":
                body = _object(body_loader(), "render cancel request")
                _reject_unknown(body, set(), "render cancel request")
            return (
                "render.cancel" if action == "render_cancel" else "render.log",
                {"job_id": _required_param(params, "job_id")},
            )
        generation = {
            "regenerate_outline": "generation.regenerate_outline",
            "generate_scenes": "generation.generate_scene_plan",
            "regenerate_scene": "generation.regenerate_scene",
            "regenerate_scene_script": "generation.regenerate_scene_script",
        }
        if action in generation:
            payload = _object(body_loader(), "regeneration request")
            _reject_unknown(
                payload,
                {"prompt_revision_id", "mock", "max_attempts"},
                "regeneration request",
            )
            if action in {"regenerate_scene", "regenerate_scene_script"}:
                payload["scene_id"] = _required_param(params, "scene_id")
            return generation[action], payload
        if action == "assemble_job":
            payload = _object(body_loader(), "assembly request")
            _reject_unknown(payload, {"max_attempts"}, "assembly request")
            return "generation.assemble_final_script", payload
        quality = {
            "validate_job": "quality.validate_artifact",
            "fact_check_job": "quality.fact_check_artifact",
            "content_quality_job": "quality.analyze_content",
        }
        if action in quality:
            payload = _object(body_loader(), "quality action request")
            _reject_unknown(
                payload,
                {"artifact_kind", "artifact_id", "revision_id"},
                "quality action request",
            )
            return quality[action], payload
        if action == "export_create":
            payload = _object(body_loader(), "export request")
            _reject_unknown(
                payload,
                {"export_id", "quality_override"},
                "export request",
            )
            return "export.create", payload
        if action == "export":
            return "export.get", {
                "export_id": _required_param(params, "export_id")
            }
        raise ValidationError(f"unsupported production HTTP action: {action}")


def _object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValidationError(f"{label} must be an object")
    return dict(value)


def _reject_unknown(data: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")


def _required_param(params: dict[str, str], field: str) -> str:
    value = params.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} route parameter is required")
    return value
