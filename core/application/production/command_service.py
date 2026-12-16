"""Validate production requests and dispatch them to the owning workflow."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Mapping

from core.application.export import FirstVideoExportService
from core.application.jobs import GenerationJobApplication, GenerationJobService
from core.application.config.effective_spec_service import (
    effective_project_spec,
)
from core.application.rendering import RenderWorkflowService
from core.application.sources import SourceService
from core.application.workflow import derive_workflow_snapshot
from core.application.workspace import TopicWorkspaceService
from core.application.workspace.artifact_editor import artifact_ref_from_api
from exceptions.validation import ValidationError


PRODUCTION_COMMAND_SCHEMA_VERSION = 1
CANONICAL_APPLICATION_GRAPH = "browser_application_v1"
SUPPORTED_PRODUCTION_COMMANDS = frozenset(
    {
        "project.snapshot",
        "generation.regenerate_outline",
        "generation.generate_scene_plan",
        "generation.regenerate_scene",
        "generation.regenerate_scene_script",
        "generation.assemble_final_script",
        "quality.validate_artifact",
        "quality.fact_check_artifact",
        "quality.analyze_content",
        "render.workspace",
        "render.plan",
        "render.start",
        "render.cancel",
        "render.log",
        "export.readiness",
        "export.list",
        "export.create",
        "export.get",
    }
)


@dataclass(frozen=True)
class ProductionCommand:
    name: str
    topic_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    schema_version: int = PRODUCTION_COMMAND_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_COMMAND_SCHEMA_VERSION:
            raise ValidationError("unsupported production command schema")
        if self.name not in SUPPORTED_PRODUCTION_COMMANDS:
            raise ValidationError(f"unsupported production command: {self.name}")
        if not isinstance(self.topic_id, str) or not self.topic_id:
            raise ValidationError("production command topic_id is required")
        _canonical_payload(self.payload)

    @property
    def command_id(self) -> str:
        encoded = json.dumps(
            self.to_dict(include_id=False),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return "production_" + hashlib.sha256(encoded).hexdigest()[:20]

    def to_dict(self, *, include_id: bool = True) -> dict[str, Any]:
        value = {
            "schema_version": self.schema_version,
            "name": self.name,
            "topic_id": self.topic_id,
            "payload": _canonical_payload(self.payload),
        }
        if include_id:
            value["command_id"] = self.command_id
        return value


@dataclass(frozen=True)
class ProductionCommandResult:
    command: ProductionCommand
    payload: Mapping[str, Any]
    http_status: int = 200

    def __post_init__(self) -> None:
        _canonical_payload(self.payload)
        if self.http_status < 200 or self.http_status > 299:
            raise ValidationError("production result status must be successful")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": PRODUCTION_COMMAND_SCHEMA_VERSION,
            "command": self.command.to_dict(),
            "http_status": self.http_status,
            "result": _canonical_payload(self.payload),
        }


class ProductionCommandService:
    """Canonical application commands shared by HTTP and CLI adapters."""

    def __init__(
        self,
        *,
        workspace: TopicWorkspaceService | None = None,
        jobs: GenerationJobApplication | None = None,
        rendering: RenderWorkflowService | None = None,
        exports: FirstVideoExportService | None = None,
        sources: SourceService | None = None,
    ) -> None:
        self.workspace = workspace or TopicWorkspaceService()
        # Only the server owner can declare previously running jobs interrupted.
        self.jobs = jobs or GenerationJobApplication(
            job_service=GenerationJobService(self.workspace.output_dir, recover_interrupted=False),
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
        )
        self.rendering = rendering or RenderWorkflowService(
            workspace_service=self.workspace,
        )
        self.exports = exports or FirstVideoExportService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
        )
        self.sources = sources or SourceService(data_dir=self.workspace.data_dir)

    def execute(self, command: ProductionCommand) -> ProductionCommandResult:
        name = command.name
        topic = command.topic_id
        data = _canonical_payload(command.payload)
        if name == "project.snapshot":
            _reject_unknown(data, set(), name)
            project_spec = effective_project_spec(
                topic,
                data_dir=self.workspace.data_dir,
            )
            workspace = self.workspace.get_workspace(topic).to_dict()
            render = self.rendering.get_workspace(topic)
            readiness = self.exports.readiness(topic)
            exports = self.exports.list_exports(topic)
            sources = self.sources.list_sources(topic)
            jobs = [
                job.to_dict()
                for job in self.jobs.job_service.list_jobs(topic_id=topic)
            ]
            workflow = derive_workflow_snapshot(
                topic,
                workspace=workspace,
                sources=sources,
                jobs=jobs,
                render=render,
                export_readiness=readiness,
                exports=exports,
            )
            return self._result(
                command,
                {
                    "schema_version": PRODUCTION_COMMAND_SCHEMA_VERSION,
                    "application_graph": CANONICAL_APPLICATION_GRAPH,
                    "effective_project_spec": project_spec.to_dict(),
                    "effective_render_spec": self.rendering.effective_spec(
                        topic,
                        {},
                    ),
                    "workflow": workflow.to_dict(),
                    "workspace": workspace,
                    "sources": sources,
                    "jobs": jobs,
                    "render": render,
                    "export_readiness": readiness,
                    "exports": exports,
                },
            )
        if name.startswith("generation."):
            return self._generation(command, data)
        if name.startswith("quality."):
            return self._quality(command, data)
        if name == "render.workspace":
            _reject_unknown(data, set(), name)
            return self._result(command, self.rendering.get_workspace(topic))
        if name == "render.plan":
            return self._result(command, self.rendering.preview_plan(topic, data))
        if name == "render.start":
            return self._result(
                command,
                self.rendering.start(topic, data),
                http_status=202,
            )
        if name == "render.cancel":
            _reject_unknown(data, {"job_id"}, name)
            return self._result(
                command,
                self.rendering.cancel(topic, _required_string(data, "job_id")),
            )
        if name == "render.log":
            _reject_unknown(data, {"job_id"}, name)
            return self._result(
                command,
                self.rendering.log(topic, _required_string(data, "job_id")),
            )
        if name == "export.readiness":
            _reject_unknown(data, set(), name)
            return self._result(command, self.exports.readiness(topic))
        if name == "export.list":
            _reject_unknown(data, set(), name)
            return self._result(command, self.exports.list_exports(topic))
        if name == "export.create":
            _reject_unknown(data, {"export_id", "quality_override"}, name)
            export_id = data.get("export_id")
            if export_id is not None and not isinstance(export_id, str):
                raise ValidationError("export_id must be a string or null")
            override = data.get("quality_override")
            if override is not None and not isinstance(override, dict):
                raise ValidationError("quality_override must be an object or null")
            return self._result(
                command,
                self.exports.create_export(
                    topic,
                    export_id=export_id,
                    quality_override=override,
                ),
                http_status=201,
            )
        if name == "export.get":
            _reject_unknown(data, {"export_id"}, name)
            return self._result(
                command,
                self.exports.get_export(
                    topic,
                    _required_string(data, "export_id"),
                ),
            )
        raise ValidationError(f"unsupported production command: {name}")

    def _generation(
        self,
        command: ProductionCommand,
        data: dict[str, Any],
    ) -> ProductionCommandResult:
        allowed = {
            "prompt_revision_id",
            "mock",
            "max_attempts",
            "execute",
            "scene_id",
        }
        _reject_unknown(data, allowed, command.name)
        options = {
            "prompt_revision_id": _optional_string(data, "prompt_revision_id"),
            "mock": _boolean(data, "mock", False),
            "max_attempts": _integer(data, "max_attempts", 1, 1, 10),
            "auto_start": not _boolean(data, "execute", False),
        }
        if command.name == "generation.regenerate_outline":
            job = self.jobs.submit_regenerate_outline(command.topic_id, **options)
        elif command.name == "generation.generate_scene_plan":
            job = self.jobs.submit_generate_scene_plan(command.topic_id, **options)
        elif command.name == "generation.regenerate_scene":
            job = self.jobs.submit_regenerate_scene(
                command.topic_id,
                _required_string(data, "scene_id"),
                **options,
            )
        elif command.name == "generation.regenerate_scene_script":
            job = self.jobs.submit_regenerate_scene_script(
                command.topic_id,
                _required_string(data, "scene_id"),
                **options,
            )
        else:
            _reject_unknown(data, {"max_attempts", "execute"}, command.name)
            job = self.jobs.submit_assembly(
                command.topic_id,
                max_attempts=_integer(data, "max_attempts", 1, 1, 10),
                auto_start=not _boolean(data, "execute", False),
            )
        if _boolean(data, "execute", False):
            job = self.jobs.execute_queued_job(job.job_id)
            status = 200
        else:
            status = 202
        return self._result(command, job.to_dict(), http_status=status)

    def _quality(
        self,
        command: ProductionCommand,
        data: dict[str, Any],
    ) -> ProductionCommandResult:
        _reject_unknown(
            data,
            {"artifact_kind", "artifact_id", "revision_id", "execute"},
            command.name,
        )
        artifact = artifact_ref_from_api(
            _required_string(data, "artifact_kind"),
            _required_string(data, "artifact_id"),
        )
        revision_id = _required_string(data, "revision_id")
        execute = _boolean(data, "execute", False)
        if command.name == "quality.validate_artifact":
            job = self.jobs.submit_validation(
                command.topic_id,
                artifact,
                revision_id,
                auto_start=not execute,
            )
        elif command.name == "quality.fact_check_artifact":
            job = self.jobs.submit_fact_check(
                command.topic_id,
                artifact,
                revision_id,
                auto_start=not execute,
            )
        else:
            job = self.jobs.submit_content_quality(
                command.topic_id,
                artifact,
                revision_id,
                auto_start=not execute,
            )
        if execute:
            job = self.jobs.execute_queued_job(job.job_id)
            status = 200
        else:
            status = 202
        return self._result(command, job.to_dict(), http_status=status)

    @staticmethod
    def _result(
        command: ProductionCommand,
        payload: Mapping[str, Any],
        *,
        http_status: int = 200,
    ) -> ProductionCommandResult:
        return ProductionCommandResult(
            command=command,
            payload=payload,
            http_status=http_status,
        )


def _canonical_payload(value: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError("production command payload must be an object")
    try:
        result = json.loads(
            json.dumps(
                dict(value),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
        )
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            "production command payload must be JSON serializable"
        ) from exc
    if not isinstance(result, dict):
        raise ValidationError("production command payload must be an object")
    return result


def _reject_unknown(data: Mapping[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: " + ", ".join(unknown)
        )


def _required_string(data: Mapping[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def _optional_string(data: Mapping[str, Any], field: str) -> str | None:
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty string or null")
    return value


def _boolean(data: Mapping[str, Any], field: str, default: bool) -> bool:
    value = data.get(field, default)
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be a boolean")
    return value


def _integer(
    data: Mapping[str, Any],
    field: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    value = data.get(field, default)
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > maximum
    ):
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return value
