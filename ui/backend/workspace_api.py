from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from typing import Any, Callable, Mapping
from urllib.parse import parse_qs, unquote, urlparse

from core.application.assets import ManualAssetService
from core.application.export import FirstVideoExportService
from core.application.projects import ProjectService
from core.application.prompts import PromptWorkspaceService
from core.application.workspace import (
    ArtifactCompareService,
    TopicWorkspaceService,
)
from core.application.jobs import GenerationJobApplication
from core.application.workspace.artifact_editor import artifact_ref_from_api
from core.application.workspace.dtos import (
    ApprovalRequest,
    DraftSaveRequest,
)
from core.domain.artifacts.errors import ArtifactConflictError
from exceptions.validation import ValidationError
from ui.backend.response import (
    json_response,
    structured_error_response,
    write_response,
)


MAX_JSON_BODY_BYTES = 1024 * 1024
MAX_BINARY_BODY_BYTES = 500 * 1024 * 1024
_ROUTE_FLAGS = re.ASCII


@dataclass(frozen=True)
class ApiError(Exception):
    code: str
    message: str
    status: int
    details: dict[str, Any] | None = None


@dataclass(frozen=True)
class _Route:
    method: str
    pattern: re.Pattern[str]
    action: str


def _route(method: str, pattern: str, action: str) -> _Route:
    return _Route(
        method=method,
        pattern=re.compile(f"^{pattern}$", _ROUTE_FLAGS),
        action=action,
    )


ROUTES = (
    _route("GET", r"/api/projects", "projects"),
    _route("POST", r"/api/projects", "project_create"),
    _route(
        "DELETE",
        r"/api/projects/(?P<topic_id>[^/]+)",
        "project_delete",
    ),
    _route("GET", r"/api/jobs", "jobs"),
    _route(
        "GET",
        r"/api/jobs/(?P<job_id>[^/]+)",
        "job",
    ),
    _route(
        "POST",
        r"/api/jobs/(?P<job_id>[^/]+)/cancel",
        "job_cancel",
    ),
    _route(
        "GET",
        r"/api/jobs/(?P<job_id>[^/]+)/log",
        "job_log",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/workspace", "workspace"),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/context",
        "context",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/context",
        "context_save",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/provider-settings",
        "provider_settings",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts",
        "prompts",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/(?P<stage>[^/]+)",
        "prompt",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/(?P<stage>[^/]+)",
        "prompt_save",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/"
        r"(?P<stage>[^/]+)/preview",
        "prompt_preview",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/"
        r"(?P<stage>[^/]+)/revisions",
        "prompt_revisions",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/"
        r"(?P<stage>[^/]+)/compare",
        "prompt_compare",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/"
        r"(?P<stage>[^/]+)/restore",
        "prompt_restore",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/prompts/"
        r"(?P<stage>[^/]+)/reset",
        "prompt_reset",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/outline", "outline"),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/outline/draft",
        "outline_draft",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/outline/approve",
        "outline_approve",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/outline/revisions",
        "outline_revisions",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/outline/restore",
        "outline_restore",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/scenes", "scenes"),
    _route("POST", r"/api/topics/(?P<topic_id>[^/]+)/scenes", "scene_add"),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/reorder",
        "scenes_reorder",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/approve-all",
        "scenes_approve_all",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/(?P<scene_id>[^/]+)",
        "scene",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/"
        r"(?P<scene_id>[^/]+)/draft",
        "scene_draft",
    ),
    _route(
        "DELETE",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/(?P<scene_id>[^/]+)",
        "scene_delete",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/scenes/"
        r"(?P<scene_id>[^/]+)/approve",
        "scene_approve",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/scene-scripts/"
        r"(?P<scene_id>[^/]+)",
        "scene_script",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/scene-scripts/"
        r"(?P<scene_id>[^/]+)/draft",
        "scene_script_draft",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/scene-scripts/"
        r"(?P<scene_id>[^/]+)/approve",
        "scene_script_approve",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/final-script",
        "final_script",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/final-script/draft",
        "final_script_draft",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/final-script/approve",
        "final_script_approve",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/final-script/assemble",
        "final_script_assemble",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/revisions",
        "artifact_revisions",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/revisions/"
        r"(?P<revision_id>[^/]+)",
        "artifact_revision",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/restore",
        "artifact_restore",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/compare",
        "artifact_compare",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/regenerate/outline",
        "regenerate_outline",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/generate/scenes",
        "generate_scenes",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/regenerate/scenes/"
        r"(?P<scene_id>[^/]+)",
        "regenerate_scene",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/regenerate/scene-scripts/"
        r"(?P<scene_id>[^/]+)",
        "regenerate_scene_script",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/assemble",
        "assemble_job",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/validate",
        "validate_job",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/fact-check",
        "fact_check_job",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/assets",
        "assets",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/assets/import",
        "asset_import",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/assets/"
        r"(?P<asset_id>[^/]+)/content",
        "asset_content",
    ),
    _route(
        "DELETE",
        r"/api/topics/(?P<topic_id>[^/]+)/assets/"
        r"(?P<asset_id>[^/]+)",
        "asset_delete",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/assets/background-music",
        "background_music",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/export/metadata",
        "youtube_metadata",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/export/readiness",
        "export_readiness",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/exports",
        "exports",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/exports",
        "export_create",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/exports/"
        r"(?P<export_id>[^/]+)",
        "export",
    ),
)


class WorkspaceApi:
    def __init__(
        self,
        workspace_service: TopicWorkspaceService | None = None,
        compare_service: ArtifactCompareService | None = None,
        job_application: GenerationJobApplication | None = None,
        project_service: ProjectService | None = None,
        prompt_service: PromptWorkspaceService | None = None,
        asset_service: ManualAssetService | None = None,
        export_service: FirstVideoExportService | None = None,
    ) -> None:
        self.workspace = workspace_service or TopicWorkspaceService()
        self.outlines = self.workspace.outline_editor
        self.scenes = self.workspace.scene_editor
        self.scene_scripts = self.workspace.scene_script_editor
        self.final_scripts = self.workspace.final_script_editor
        self.compare_service = compare_service or ArtifactCompareService(
            editor=self.workspace.editor
        )
        self.jobs = job_application or GenerationJobApplication(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
        )
        self.projects = project_service or ProjectService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
        )
        self.prompts = prompt_service or PromptWorkspaceService(
            self.workspace.prompt_service
        )
        self.assets = asset_service or ManualAssetService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
        )
        self.exports = export_service or FirstVideoExportService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
            project_service=self.projects,
            asset_service=self.assets,
        )

    def dispatch(
        self,
        handler: BaseHTTPRequestHandler,
        method: str,
        raw_target: str,
    ) -> bool:
        parsed = urlparse(raw_target)
        path = unquote(parsed.path)
        path_matches = [
            (route, route.pattern.fullmatch(path))
            for route in ROUTES
            if route.pattern.fullmatch(path) is not None
        ]
        if not path_matches:
            return False
        selected = next(
            (
                (route, match)
                for route, match in path_matches
                if route.method == method
            ),
            None,
        )
        if selected is None:
            allowed = sorted({route.method for route, _ in path_matches})
            raise ApiError(
                "METHOD_NOT_ALLOWED",
                f"Method {method} is not allowed for this endpoint",
                405,
                {"allowed_methods": allowed},
            )
        route, match = selected
        if match is None:
            return False
        params = match.groupdict()
        query = parse_qs(parsed.query, keep_blank_values=True)
        if route.action == "asset_content":
            asset = self.assets.get_asset(
                params["topic_id"],
                params["asset_id"],
            )
            path = self.assets.asset_path(params["topic_id"], asset)
            content_type = (
                mimetypes.guess_type(asset["original_name"])[0]
                or "application/octet-stream"
            )
            write_response(
                handler,
                path.read_bytes(),
                content_type,
                200,
            )
            return True
        result, status = self._execute(
            route.action,
            params,
            query,
            lambda: read_json_body(handler),
            lambda: read_binary_body(handler),
        )
        json_response(handler, result, status=status)
        return True

    def _execute(
        self,
        action: str,
        params: dict[str, str],
        query: dict[str, list[str]],
        body_loader: Callable[[], dict[str, Any]],
        binary_loader: Callable[[], bytes],
    ) -> tuple[dict[str, Any], int]:
        if action == "projects":
            return {"projects": self.projects.list_projects()}, 200
        if action == "project_create":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "topic_id",
                    "title",
                    "context",
                    "niche",
                    "language",
                    "style",
                    "target_duration_sec",
                },
                "project create request",
            )
            return self.projects.create_project(
                topic_id=_required_string(data, "topic_id"),
                title=_required_string(data, "title"),
                context=_optional_string(
                    data,
                    "context",
                    allow_empty=False,
                ),
                niche=_optional_string(data, "niche"),
                language=_default_string(data, "language", "en"),
                style=_default_string(data, "style", "documentary"),
                target_duration_sec=_default_integer(
                    data,
                    "target_duration_sec",
                    1800,
                    minimum=60,
                    maximum=6 * 60 * 60,
                ),
            ), 201
        if action == "project_delete":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"confirmation"},
                "project delete request",
            )
            return self.projects.delete_project(
                params["topic_id"],
                confirmation=_required_string(data, "confirmation"),
            ), 200
        if action == "jobs":
            _reject_unknown_query_fields(query, {"topic_id"})
            topic_id = _optional_query_value(query, "topic_id")
            return {
                "jobs": [
                    job.to_dict()
                    for job in self.jobs.job_service.list_jobs(
                        topic_id=topic_id
                    )
                ]
            }, 200
        if action == "job":
            return self.jobs.job_service.get_job(
                params["job_id"]
            ).to_dict(), 200
        if action == "job_cancel":
            return self.jobs.job_service.request_cancellation(
                params["job_id"]
            ).to_dict(), 200
        if action == "job_log":
            job = self.jobs.job_service.get_job(params["job_id"])
            path = self.jobs.job_service.store.log_path(job.job_id)
            text = (
                path.read_text(encoding="utf-8")
                if path.is_file()
                else ""
            )
            return {"job_id": job.job_id, "log": text}, 200

        topic_id = params["topic_id"]
        if action == "workspace":
            return self.workspace.get_workspace(topic_id).to_dict(), 200
        if action == "context":
            return self.projects.get_context(topic_id), 200
        if action == "context_save":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"content", "expected_content_sha256"},
                "context save request",
            )
            return self.projects.save_context(
                topic_id,
                content=_required_string(data, "content"),
                expected_content_sha256=_required_string(
                    data,
                    "expected_content_sha256",
                ),
            ), 200
        if action == "provider_settings":
            return self.projects.provider_settings(topic_id), 200
        if action == "prompts":
            return self.prompts.list_stages(topic_id), 200
        if action == "prompt":
            return self.prompts.get_stage(
                topic_id,
                params["stage"],
            ), 200
        if action == "prompt_save":
            return self.prompts.save_revision(
                topic_id,
                params["stage"],
                body_loader(),
            ), 201
        if action == "prompt_preview":
            return self.prompts.preview(
                topic_id,
                params["stage"],
                body_loader(),
            ), 200
        if action == "prompt_revisions":
            return self.prompts.list_history(
                topic_id,
                params["stage"],
            ), 200
        if action == "prompt_compare":
            return self.prompts.compare(
                topic_id,
                params["stage"],
                _single_query_value(query, "left_revision_id"),
                _single_query_value(query, "right_revision_id"),
            ), 200
        if action in {"prompt_restore", "prompt_reset"}:
            data = body_loader()
            expected = _required_string(
                data,
                "expected_content_sha256",
            )
            if action == "prompt_reset":
                _reject_unknown_fields(
                    data,
                    {"expected_content_sha256"},
                    "prompt reset request",
                )
                return self.prompts.reset(
                    topic_id,
                    params["stage"],
                    expected_content_sha256=expected,
                ), 200
            _reject_unknown_fields(
                data,
                {"prompt_revision_id", "expected_content_sha256"},
                "prompt restore request",
            )
            return self.prompts.restore(
                topic_id,
                params["stage"],
                prompt_revision_id=_required_string(
                    data,
                    "prompt_revision_id",
                ),
                expected_content_sha256=expected,
            ), 201
        if action == "outline":
            return self.outlines.get_outline(topic_id).to_dict(), 200
        if action == "outline_draft":
            result = self.outlines.save_outline_draft(
                topic_id,
                DraftSaveRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "outline_approve":
            result = self.outlines.approve_outline(
                topic_id,
                ApprovalRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "outline_revisions":
            return {
                "revisions": [
                    revision.to_dict()
                    for revision in self.outlines.list_outline_revisions(
                        topic_id
                    )
                ]
            }, 200
        if action == "outline_restore":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "revision_id",
                    "expected_current_content_sha256",
                    "restored_by",
                },
                "outline restore request",
            )
            result = self.outlines.restore_outline_revision(
                topic_id,
                _required_string(data, "revision_id"),
                expected_current_content_sha256=_optional_string(
                    data,
                    "expected_current_content_sha256",
                ),
                restored_by=_default_string(
                    data,
                    "restored_by",
                    "workspace",
                ),
            )
            return result.to_dict(), 200
        if action == "scenes":
            return self.scenes.list_scenes(topic_id).to_dict(), 200
        if action == "scene":
            return self.scenes.get_scene(
                topic_id,
                params["scene_id"],
            ).to_dict(), 200
        if action == "scene_draft":
            result = self.scenes.save_scene_draft(
                topic_id,
                params["scene_id"],
                DraftSaveRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "scene_add":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "scene",
                    "expected_scene_plan_content_sha256",
                    "updated_by",
                },
                "scene create request",
            )
            scene = _required_mapping(data, "scene")
            result = self.scenes.add_scene(
                topic_id,
                scene,
                expected_scene_plan_content_sha256=_required_string(
                    data,
                    "expected_scene_plan_content_sha256",
                ),
                updated_by=_default_string(
                    data,
                    "updated_by",
                    "workspace",
                ),
            )
            return result.to_dict(), 201
        if action == "scene_delete":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "expected_scene_plan_content_sha256",
                    "expected_scene_content_sha256",
                    "confirm",
                    "updated_by",
                },
                "scene delete request",
            )
            result = self.scenes.delete_scene(
                topic_id,
                params["scene_id"],
                expected_scene_plan_content_sha256=_required_string(
                    data,
                    "expected_scene_plan_content_sha256",
                ),
                expected_scene_content_sha256=_required_string(
                    data,
                    "expected_scene_content_sha256",
                ),
                confirm=_required_bool(data, "confirm"),
                updated_by=_default_string(
                    data,
                    "updated_by",
                    "workspace",
                ),
            )
            return result.to_dict(), 200
        if action == "scenes_reorder":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "scene_ids",
                    "expected_scene_plan_content_sha256",
                    "updated_by",
                },
                "scene reorder request",
            )
            result = self.scenes.reorder_scenes(
                topic_id,
                _required_string_list(data, "scene_ids"),
                expected_scene_plan_content_sha256=_required_string(
                    data,
                    "expected_scene_plan_content_sha256",
                ),
                updated_by=_default_string(
                    data,
                    "updated_by",
                    "workspace",
                ),
            )
            return result.to_dict(), 200
        if action == "scene_approve":
            result = self.scenes.approve_scene(
                topic_id,
                params["scene_id"],
                ApprovalRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "scenes_approve_all":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"approved_by", "comment"},
                "scene approve-all request",
            )
            result = self.scenes.approve_all_scenes(
                topic_id,
                approved_by=_default_string(
                    data,
                    "approved_by",
                    "workspace",
                ),
                comment=_optional_string(data, "comment", allow_empty=True),
            )
            return result, 200
        if action == "scene_script":
            return self.scene_scripts.get_scene_script(
                topic_id,
                params["scene_id"],
            ).to_dict(), 200
        if action == "scene_script_draft":
            result = self.scene_scripts.save_scene_script_draft(
                topic_id,
                params["scene_id"],
                DraftSaveRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "scene_script_approve":
            result = self.scene_scripts.approve_scene_script(
                topic_id,
                params["scene_id"],
                ApprovalRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "final_script":
            return self.final_scripts.get_final_script(
                topic_id
            ).to_dict(), 200
        if action == "final_script_draft":
            result = self.final_scripts.save_final_script_draft(
                topic_id,
                DraftSaveRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "final_script_approve":
            result = self.final_scripts.approve_final_script(
                topic_id,
                ApprovalRequest.from_dict(body_loader()),
            )
            return result.to_dict(), 200
        if action == "final_script_assemble":
            data = body_loader()
            _reject_unknown_fields(
                data,
                set(),
                "final script assembly request",
            )
            return (
                self.final_scripts.assemble_from_approved_scene_scripts(
                    topic_id
                ),
                201,
            )
        if action in {
            "artifact_revisions",
            "artifact_revision",
            "artifact_restore",
        }:
            artifact_ref = artifact_ref_from_api(
                params["kind"],
                params["artifact_id"],
            )
            if action == "artifact_revisions":
                return {
                    "artifact_ref": artifact_ref.to_dict(),
                    "revisions": [
                        revision.to_dict()
                        for revision in self.workspace.editor.list_revisions(
                            topic_id,
                            artifact_ref,
                        )
                    ],
                }, 200
            if action == "artifact_revision":
                revision = (
                    self.workspace.editor.revision_store.load_revision(
                        topic_id,
                        artifact_ref,
                        params["revision_id"],
                    )
                )
                return revision.to_dict(), 200
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "revision_id",
                    "expected_current_content_sha256",
                    "restored_by",
                },
                "artifact restore request",
            )
            result = self.workspace.editor.restore_revision(
                topic_id,
                artifact_ref,
                _required_string(data, "revision_id"),
                expected_current_content_sha256=_optional_string(
                    data,
                    "expected_current_content_sha256",
                ),
                restored_by=_default_string(
                    data,
                    "restored_by",
                    "workspace",
                ),
            )
            return result.to_dict(), 201
        if action == "artifact_compare":
            artifact_ref = artifact_ref_from_api(
                params["kind"],
                params["artifact_id"],
            )
            result = self.compare_service.compare(
                topic_id,
                artifact_ref,
                _single_query_value(query, "left_revision_id"),
                _single_query_value(query, "right_revision_id"),
            )
            return result.to_dict(), 200
        if action == "regenerate_outline":
            options = _generation_options(body_loader())
            job = self.jobs.submit_regenerate_outline(
                topic_id,
                **options,
            )
            return job.to_dict(), 202
        if action == "generate_scenes":
            options = _generation_options(body_loader())
            job = self.jobs.submit_generate_scene_plan(
                topic_id,
                **options,
            )
            return job.to_dict(), 202
        if action == "regenerate_scene":
            options = _generation_options(body_loader())
            job = self.jobs.submit_regenerate_scene(
                topic_id,
                params["scene_id"],
                **options,
            )
            return job.to_dict(), 202
        if action == "regenerate_scene_script":
            options = _generation_options(body_loader())
            job = self.jobs.submit_regenerate_scene_script(
                topic_id,
                params["scene_id"],
                **options,
            )
            return job.to_dict(), 202
        if action == "assemble_job":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"max_attempts"},
                "assembly request",
            )
            job = self.jobs.submit_assembly(
                topic_id,
                max_attempts=_default_integer(
                    data,
                    "max_attempts",
                    1,
                    minimum=1,
                    maximum=10,
                ),
            )
            return job.to_dict(), 202
        if action in {"validate_job", "fact_check_job"}:
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"artifact_kind", "artifact_id", "revision_id"},
                "quality action request",
            )
            artifact_ref = artifact_ref_from_api(
                _required_string(data, "artifact_kind"),
                _required_string(data, "artifact_id"),
            )
            revision_id = _required_string(data, "revision_id")
            job = (
                self.jobs.submit_validation(
                    topic_id,
                    artifact_ref,
                    revision_id,
                )
                if action == "validate_job"
                else self.jobs.submit_fact_check(
                    topic_id,
                    artifact_ref,
                    revision_id,
                )
            )
            return job.to_dict(), 202
        if action == "assets":
            return self.assets.list_assets(topic_id), 200
        if action == "asset_import":
            _reject_unknown_query_fields(
                query,
                {"kind", "filename", "scene_id"},
            )
            return self.assets.import_asset(
                topic_id,
                kind=_single_query_value(query, "kind"),
                filename=_single_query_value(query, "filename"),
                scene_id=_optional_query_value(query, "scene_id"),
                content=binary_loader(),
            ), 201
        if action == "asset_delete":
            return self.assets.delete_asset(
                topic_id,
                params["asset_id"],
            ), 200
        if action == "background_music":
            return self.assets.update_background_music(
                topic_id,
                body_loader(),
            ), 200
        if action == "youtube_metadata":
            return self.assets.update_youtube_metadata(
                topic_id,
                body_loader(),
            ), 200
        if action == "export_readiness":
            return self.exports.readiness(topic_id), 200
        if action == "exports":
            return self.exports.list_exports(topic_id), 200
        if action == "export_create":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"export_id"},
                "export request",
            )
            return self.exports.create_export(
                topic_id,
                export_id=_optional_string(data, "export_id"),
            ), 201
        if action == "export":
            return self.exports.get_export(
                topic_id,
                params["export_id"],
            ), 200
        raise ApiError("INTERNAL_ERROR", "Unknown API action", 500)


def handle_workspace_request(
    handler: BaseHTTPRequestHandler,
    method: str,
    router: WorkspaceApi,
) -> bool:
    try:
        return router.dispatch(handler, method, handler.path)
    except ApiError as exc:
        structured_error_response(
            handler,
            code=exc.code,
            message=exc.message,
            status=exc.status,
            details=exc.details,
        )
    except ArtifactConflictError as exc:
        structured_error_response(
            handler,
            code="ARTIFACT_CONFLICT",
            message=str(exc),
            status=409,
        )
    except FileNotFoundError:
        structured_error_response(
            handler,
            code="NOT_FOUND",
            message="Requested resource was not found",
            status=404,
        )
    except ValidationError as exc:
        message = str(exc)
        not_found = (
            message.startswith("Unknown topic:")
            or message.startswith("Topic folder not found:")
            or " scene not found:" in message
            or message.startswith("scene not found:")
            or message.startswith("active scene not found:")
            or message.startswith("asset not found:")
            or message.startswith("export not found:")
            or message.startswith("generation job not found:")
        )
        structured_error_response(
            handler,
            code="NOT_FOUND" if not_found else "VALIDATION_ERROR",
            message=message,
            status=404 if not_found else 400,
        )
    except Exception:
        structured_error_response(
            handler,
            code="INTERNAL_ERROR",
            message="The workspace request could not be completed",
            status=500,
        )
    return True


def read_json_body(
    handler: BaseHTTPRequestHandler,
) -> dict[str, Any]:
    content_type = handler.headers.get("Content-Type", "")
    media_type, charset = _parse_content_type(content_type)
    if media_type != "application/json":
        raise ApiError(
            "UNSUPPORTED_MEDIA_TYPE",
            "Content-Type must be application/json",
            415,
        )
    if charset not in {None, "utf-8", "utf8"}:
        raise ApiError(
            "UNSUPPORTED_MEDIA_TYPE",
            "JSON request charset must be UTF-8",
            415,
        )
    raw_length = handler.headers.get("Content-Length")
    if raw_length is None:
        raise ApiError(
            "INVALID_REQUEST",
            "Content-Length is required",
            400,
        )
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise ApiError(
            "INVALID_REQUEST",
            "Content-Length must be an integer",
            400,
        ) from exc
    if length < 0:
        raise ApiError(
            "INVALID_REQUEST",
            "Content-Length must not be negative",
            400,
        )
    if length > MAX_JSON_BODY_BYTES:
        # On Windows, closing a socket with a small unread request body can
        # reset the connection before the client receives the structured 413
        # response. Drain only bytes that are immediately available for a
        # tightly bounded overage; a header-only or very large request still
        # fails promptly without an unbounded read.
        if length <= MAX_JSON_BODY_BYTES + 64 * 1024:
            _drain_available_body(handler, length)
        raise ApiError(
            "PAYLOAD_TOO_LARGE",
            f"JSON body exceeds {MAX_JSON_BODY_BYTES} bytes",
            413,
        )
    raw = handler.rfile.read(length)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ApiError(
            "INVALID_ENCODING",
            "JSON body must use UTF-8 encoding",
            400,
        ) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ApiError(
            "MALFORMED_JSON",
            "Request body is not valid JSON",
            400,
            {"line": exc.lineno, "column": exc.colno},
        ) from exc
    if not isinstance(data, dict):
        raise ApiError(
            "INVALID_JSON_SCHEMA",
            "JSON request body must be an object",
            400,
        )
    return data


def _drain_available_body(
    handler: BaseHTTPRequestHandler,
    length: int,
) -> None:
    connection = handler.connection
    previous_timeout = connection.gettimeout()
    remaining = length
    try:
        connection.settimeout(0.1)
        while remaining > 0:
            chunk = handler.rfile.read1(min(64 * 1024, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
    except OSError:
        pass
    finally:
        connection.settimeout(previous_timeout)


def read_binary_body(handler: BaseHTTPRequestHandler) -> bytes:
    content_type = handler.headers.get("Content-Type", "")
    media_type, _ = _parse_content_type(content_type)
    if media_type != "application/octet-stream":
        raise ApiError(
            "UNSUPPORTED_MEDIA_TYPE",
            "Asset uploads must use application/octet-stream",
            415,
        )
    raw_length = handler.headers.get("Content-Length")
    if raw_length is None:
        raise ApiError(
            "INVALID_REQUEST",
            "Content-Length is required",
            400,
        )
    try:
        length = int(raw_length)
    except ValueError as exc:
        raise ApiError(
            "INVALID_REQUEST",
            "Content-Length must be an integer",
            400,
        ) from exc
    if length <= 0:
        raise ApiError(
            "INVALID_REQUEST",
            "Asset body must not be empty",
            400,
        )
    if length > MAX_BINARY_BODY_BYTES:
        raise ApiError(
            "PAYLOAD_TOO_LARGE",
            f"Asset body exceeds {MAX_BINARY_BODY_BYTES} bytes",
            413,
        )
    return handler.rfile.read(length)


def _parse_content_type(value: str) -> tuple[str, str | None]:
    parts = [part.strip() for part in value.split(";")]
    media_type = parts[0].lower()
    charset = None
    for parameter in parts[1:]:
        name, separator, raw_value = parameter.partition("=")
        if separator and name.strip().lower() == "charset":
            charset = raw_value.strip().strip('"').lower()
    return media_type, charset


def _reject_unknown_fields(
    data: Mapping[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )


def _required_string(data: Mapping[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def _default_string(
    data: Mapping[str, Any],
    field: str,
    default: str,
) -> str:
    value = data.get(field, default)
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field} must be a non-empty string")
    return value


def _optional_string(
    data: Mapping[str, Any],
    field: str,
    *,
    allow_empty: bool = False,
) -> str | None:
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be a string or null")
    if not value and not allow_empty:
        raise ValidationError(
            f"{field} must be a non-empty string or null"
        )
    return value


def _required_mapping(
    data: Mapping[str, Any],
    field: str,
) -> dict[str, Any]:
    value = data.get(field)
    if not isinstance(value, dict):
        raise ValidationError(f"{field} must be an object")
    return dict(value)


def _required_bool(data: Mapping[str, Any], field: str) -> bool:
    value = data.get(field)
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be a boolean")
    return value


def _required_string_list(
    data: Mapping[str, Any],
    field: str,
) -> list[str]:
    value = data.get(field)
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ValidationError(
            f"{field} must be a list of non-empty strings"
        )
    return list(value)


def _single_query_value(
    query: Mapping[str, list[str]],
    field: str,
) -> str:
    values = query.get(field)
    if values is None or len(values) != 1 or not values[0]:
        raise ValidationError(
            f"{field} must be provided exactly once"
        )
    return values[0]


def _generation_options(data: dict[str, Any]) -> dict[str, Any]:
    _reject_unknown_fields(
        data,
        {"prompt_revision_id", "mock", "max_attempts"},
        "regeneration request",
    )
    return {
        "prompt_revision_id": _optional_string(
            data,
            "prompt_revision_id",
        ),
        "mock": _default_bool(data, "mock", False),
        "max_attempts": _default_integer(
            data,
            "max_attempts",
            1,
            minimum=1,
            maximum=10,
        ),
    }


def _default_bool(
    data: Mapping[str, Any],
    field: str,
    default: bool,
) -> bool:
    value = data.get(field, default)
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be a boolean")
    return value


def _default_integer(
    data: Mapping[str, Any],
    field: str,
    default: int,
    *,
    minimum: int,
    maximum: int,
) -> int:
    value = data.get(field, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer")
    if not minimum <= value <= maximum:
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return value


def _reject_unknown_query_fields(
    query: Mapping[str, list[str]],
    allowed: set[str],
) -> None:
    unknown = sorted(set(query) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown query parameters: {', '.join(unknown)}"
        )


def _optional_query_value(
    query: Mapping[str, list[str]],
    field: str,
) -> str | None:
    values = query.get(field)
    if values is None:
        return None
    if len(values) != 1 or not values[0]:
        raise ValidationError(
            f"{field} must be provided at most once"
        )
    return values[0]
