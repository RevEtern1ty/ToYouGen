from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from core.application.artifacts.approval_service import ApprovalService
from core.application.artifacts.compare_service import ArtifactCompareService
from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.editor_lock_service import (
    EditorLockConflict,
    ensure_editor_artifact_unlocked,
)
from core.application.artifacts.export_service import ExportService
from core.application.artifacts.restore_service import ArtifactRestoreService
from core.application.artifacts.scene_plan_service import ScenePlanService
from core.application.generation.selective_regeneration_service import (
    SelectiveRegenerationService,
)
from core.application.prompts.prompt_render_service import PromptRenderService
from core.application.prompts.prompt_template_service import PromptTemplateService
from core.application.quality.quality_action_service import QualityActionService
from core.application.export.video_package_service import VideoPackageService
from core.application.topic.project_lifecycle_service import ProjectLifecycleService
from core.domain.artifacts.approval import ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.service.provider_diagnostics_service import ProviderDiagnosticsService
from core.service.quality_report_service import QualityReportService
from core.service.topic_workspace_service import TopicWorkspaceService
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.revision_store import RevisionStore
from exceptions.validation import ValidationError as CoreValidationError
from ui.backend.command_builder import (
    build_delete_command,
    build_run_command,
    build_topic_command,
)
from ui.backend.contract import build_ui_contract
from ui.backend.job_runner import cancel_job, get_job, list_jobs, start_job
from ui.backend.command_runner import run_command
from ui.backend.response import error_response, json_response, text_response
from ui.backend.validation import ValidationError


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/frontend/index.html": ("index.html", "text/html; charset=utf-8"),
    "/frontend/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/frontend/app.js": ("app.js", "application/javascript; charset=utf-8"),
}
MAX_REQUEST_BYTES = 2 * 1024 * 1024
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class UIHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if not self.validate_request(mutating=False):
            return
        parsed = urlparse(self.path)
        path = parsed.path

        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            self.serve_frontend_file(filename, content_type)
            return

        if path == "/api/topics":
            self.handle_topics_get()
            return

        topic_summary = topic_summary_from_path(path)
        if topic_summary:
            self.handle_topic_get(topic_summary)
            return

        if path == "/api/jobs":
            json_response(self, {"jobs": [job.to_dict() for job in list_jobs()]})
            return

        job_id = job_status_from_path(path)
        if job_id:
            job = get_job(job_id)
            if not job:
                error_response(self, "Job not found", status=404)
                return
            json_response(self, job.to_dict())
            return

        workspace_topic = workspace_topic_from_path(path)
        if workspace_topic:
            try:
                workspace = TopicWorkspaceService().load_workspace(workspace_topic)
            except CoreValidationError as exc:
                error_response(self, str(exc), status=400)
                return
            json_response(self, workspace.to_dict())
            return

        quality_route = quality_route_from_path(path, parsed.query)
        if quality_route:
            self.handle_quality_get(quality_route)
            return

        diagnostics_topic = diagnostics_topic_from_path(path)
        if diagnostics_topic:
            self.handle_diagnostics_get(diagnostics_topic)
            return

        artifact_route = artifact_route_from_path(path, parsed.query)
        if artifact_route:
            self.handle_artifact_get(artifact_route)
            return

        prompt_route = prompt_route_from_path(path)
        if prompt_route and prompt_route["action"] in {"get", "history"}:
            self.handle_prompt_get(prompt_route)
            return

        if path == "/api/contract":
            json_response(self, build_ui_contract())
            return

        error_response(self, "Not found", status=404)

    def do_PUT(self) -> None:
        if not self.validate_request(mutating=True):
            return
        parsed = urlparse(self.path)
        artifact_route = artifact_route_from_path(parsed.path, parsed.query)
        if artifact_route and artifact_route["action"] == "draft":
            self.handle_artifact_draft_put(artifact_route)
            return

        prompt_route = prompt_route_from_path(parsed.path)
        if prompt_route and prompt_route["action"] == "get":
            self.handle_prompt_put(prompt_route)
            return

        error_response(self, "Not found", status=404)

    def do_POST(self) -> None:
        if not self.validate_request(mutating=True):
            return
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/topics":
            self.handle_topic_create_post()
            return

        archive_topic = topic_archive_from_path(path)
        if archive_topic:
            self.handle_topic_archive_post(archive_topic)
            return

        artifact_route = artifact_route_from_path(path, parsed.query)
        if artifact_route and artifact_route["action"] in {"approve", "restore", "reorder"}:
            self.handle_artifact_post(artifact_route)
            return

        prompt_route = prompt_route_from_path(path)
        if prompt_route and prompt_route["action"] in {"render", "restore"}:
            self.handle_prompt_post(prompt_route)
            return

        regenerate_topic = regenerate_topic_from_path(path)
        if regenerate_topic:
            self.handle_regenerate_post(regenerate_topic)
            return

        export_topic = export_topic_from_path(path)
        if export_topic:
            self.handle_export_post(export_topic)
            return

        quality_action_route = quality_action_route_from_path(path)
        if quality_action_route:
            self.handle_quality_action_post(quality_action_route)
            return

        cancel_job_id = job_cancel_from_path(path)
        if cancel_job_id:
            job = cancel_job(cancel_job_id)
            if not job:
                error_response(self, "Job not found", status=404)
                return
            json_response(self, job.to_dict())
            return

        if path == "/api/jobs":
            payload = self.read_json()
            action = str(payload.get("action", "run")).strip()
            try:
                args = build_command(action, payload)
                job = start_job(args)
            except (ValidationError, OSError) as exc:
                error_response(self, str(exc), status=400)
                return
            json_response(self, job.to_dict(), status=202)
            return

        if path not in {"/api/command", "/api/run"}:
            error_response(self, "Not found", status=404)
            return

        payload = self.read_json()
        action = str(payload.get("action", "run")).strip()

        try:
            args = build_command(action, payload)
        except ValidationError as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, run_command(args).to_dict())

    def handle_topics_get(self) -> None:
        try:
            topics = ProjectLifecycleService().list_projects()
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, {"topics": [topic.to_dict() for topic in topics]})

    def handle_topic_get(self, topic: str) -> None:
        try:
            project = ProjectLifecycleService().open_project(topic)
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, {"topic": project.to_dict()})

    def handle_topic_create_post(self) -> None:
        payload = self.read_json()
        topic = payload.get("topic") or payload.get("id") or payload.get("name")
        if not topic:
            error_response(self, "Topic is required", status=400)
            return

        try:
            project = ProjectLifecycleService().create_project(
                str(topic),
                title=optional_str(payload.get("title")),
                status=str(payload.get("status") or "draft"),
                niche=optional_str(payload.get("niche")),
                cluster=optional_str(payload.get("cluster")),
                episode=optional_int(payload.get("episode")),
                overwrite=payload.get("overwrite") is True,
            )
        except (CoreValidationError, ValueError, TypeError, OSError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, {"topic": project.to_dict()}, status=201)

    def handle_topic_archive_post(self, topic: str) -> None:
        try:
            project = ProjectLifecycleService().archive_project(topic)
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, {"topic": project.to_dict()})

    def handle_artifact_get(self, route: dict[str, str | None]) -> None:
        topic = str(route["topic"])
        artifact_ref = _artifact_ref(route)
        revision_store = RevisionStore()
        draft_store = DraftStore()

        try:
            if route["action"] == "revisions":
                revisions = revision_store.list_revisions(topic, artifact_ref)
                json_response(
                    self,
                    {"revisions": [revision.to_dict() for revision in revisions]},
                )
                return

            if route["action"] == "compare":
                left_revision_id = route.get("left")
                right_revision_id = route.get("right")
                if not left_revision_id or not right_revision_id:
                    raise CoreValidationError(
                        "Compare requires left and right revision ids"
                    )
                result = ArtifactCompareService(revision_store).compare_revisions(
                    topic,
                    artifact_ref,
                    left_revision_id,
                    right_revision_id,
                )
                json_response(self, result.to_dict())
                return

            if route["action"] == "draft":
                draft = draft_store.load_current_draft(topic, artifact_ref)
                json_response(self, draft.to_dict())
                return
        except CoreValidationError as exc:
            error_response(self, str(exc), status=400)
            return

        error_response(self, "Not found", status=404)

    def handle_artifact_draft_put(self, route: dict[str, str | None]) -> None:
        payload = self.read_json()
        topic = str(route["topic"])
        artifact_ref = _artifact_ref(route)
        base_revision_id = payload.get("base_revision_id")
        base_sha256 = payload.get("base_sha256")
        if not base_revision_id or not base_sha256:
            error_response(
                self,
                "Draft save requires base_revision_id and base_sha256",
                status=400,
            )
            return

        try:
            ensure_editor_artifact_unlocked(topic, artifact_ref)
            draft = ArtifactDraftService().save_current_draft(
                topic,
                artifact_ref,
                base_revision_id=str(base_revision_id),
                base_sha256=str(base_sha256),
                content=payload.get("content"),
                editor_state=_optional_mapping(payload.get("editor_state")),
            )
        except EditorLockConflict as exc:
            error_response(self, str(exc), status=409)
            return
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, draft.to_dict())

    def handle_quality_get(self, route: dict[str, str | None]) -> None:
        try:
            report = QualityReportService().load_quality_report(
                str(route["topic"]),
                target=route.get("target"),
                revision_id=route.get("revision_id"),
            )
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, report)

    def handle_quality_action_post(self, route: dict[str, str]) -> None:
        payload = self.read_json()
        service = QualityActionService()
        target = str(payload.get("target") or "approved")
        revision_id = optional_str(payload.get("revision_id") or payload.get("revision"))

        try:
            if route["action"] == "validate":
                result = service.validate_final_script(
                    route["topic"],
                    target=target,
                    revision_id=revision_id,
                )
            else:
                result = service.fact_check_final_script(
                    route["topic"],
                    target=target,
                    revision_id=revision_id,
                )
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, result.to_dict())

    def handle_diagnostics_get(self, topic: str) -> None:
        try:
            diagnostics = ProviderDiagnosticsService().list_diagnostics(topic)
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, diagnostics)

    def handle_artifact_post(self, route: dict[str, str | None]) -> None:
        payload = self.read_json()
        topic = str(route["topic"])
        artifact_ref = _artifact_ref(route)

        try:
            ensure_editor_artifact_unlocked(topic, artifact_ref)
            if route["action"] == "approve":
                target_kind = ApprovalTargetKind(
                    str(payload.get("target_kind") or payload.get("target") or "")
                )
                target_id = payload.get("target_id") or payload.get("id")
                comment = optional_str(payload.get("comment"))
                service = ApprovalService()
                if target_kind == ApprovalTargetKind.REVISION:
                    if not target_id:
                        raise CoreValidationError("Revision approval requires target_id")
                    approval = service.approve_revision(
                        topic,
                        artifact_ref,
                        str(target_id),
                        comment=comment,
                    )
                else:
                    approval = service.approve_current_draft(
                        topic,
                        artifact_ref,
                        comment=comment,
                    )
                json_response(self, approval.to_dict())
                return

            if route["action"] == "restore":
                revision_id = payload.get("revision_id") or payload.get("revision")
                if not revision_id:
                    raise CoreValidationError("Restore requires revision_id")
                revision, approval = ArtifactRestoreService().restore_revision(
                    topic,
                    artifact_ref,
                    str(revision_id),
                    approve=payload.get("approve") is not False,
                    comment=optional_str(payload.get("comment")),
                )
                json_response(
                    self,
                    {
                        "revision": revision.to_dict(),
                        "approval": approval.to_dict() if approval else None,
                    },
                )
                return

            if route["action"] == "reorder":
                if artifact_ref.kind != ArtifactKind.SCENES:
                    raise CoreValidationError("Only scenes artifacts can be reordered")
                scene_ids = payload.get("scene_ids") or payload.get("order")
                if not isinstance(scene_ids, list):
                    raise CoreValidationError("Reorder requires scene_ids list")
                base_revision_id = payload.get("base_revision_id")
                base_sha256 = payload.get("base_sha256")
                if not base_revision_id or not base_sha256:
                    raise CoreValidationError(
                        "Reorder requires base_revision_id and base_sha256"
                    )
                draft = ScenePlanService().reorder_scenes(
                    topic,
                    base_revision_id=str(base_revision_id),
                    base_sha256=str(base_sha256),
                    scene_ids=[str(scene_id) for scene_id in scene_ids],
                )
                json_response(self, draft.to_dict())
                return
        except EditorLockConflict as exc:
            error_response(self, str(exc), status=409)
            return
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        error_response(self, "Not found", status=404)

    def handle_prompt_get(self, route: dict[str, str | None]) -> None:
        store = PromptTemplateStore()
        service = PromptTemplateService(store)
        topic = str(route["topic"])
        stage = _prompt_stage(route)

        try:
            if route["action"] == "get":
                json_response(self, service.get_current_template(topic, stage).to_dict())
                return
            if route["action"] == "history":
                revisions = service.list_revisions(topic, stage)
                json_response(
                    self,
                    {"revisions": [revision.to_dict() for revision in revisions]},
                )
                return
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        error_response(self, "Not found", status=404)

    def handle_prompt_put(self, route: dict[str, str | None]) -> None:
        payload = self.read_json()
        try:
            revision = PromptTemplateService().save_template(
                str(route["topic"]),
                _prompt_stage(route),
                system_template=str(payload.get("system_template", "")),
                user_template=str(payload.get("user_template", "")),
                variables_schema=_optional_mapping(payload.get("variables_schema")),
                metadata=_optional_mapping(payload.get("metadata")),
            )
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, revision.to_dict())

    def handle_prompt_post(self, route: dict[str, str | None]) -> None:
        payload = self.read_json()
        topic = str(route["topic"])
        stage = _prompt_stage(route)

        try:
            if route["action"] == "render":
                variables = payload.get("variables") or payload.get("variables_override") or {}
                if not isinstance(variables, dict):
                    raise CoreValidationError("Prompt render variables must be an object")
                rendered = PromptRenderService().render(topic, stage, variables)
                json_response(self, rendered.to_dict())
                return

            if route["action"] == "restore":
                revision_id = payload.get("revision_id") or payload.get("revision")
                if not revision_id:
                    raise CoreValidationError("Prompt restore requires revision_id")
                revision = PromptTemplateService().restore_template(
                    topic,
                    stage,
                    str(revision_id),
                )
                json_response(self, revision.to_dict())
                return
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        error_response(self, "Not found", status=404)

    def handle_regenerate_post(self, topic: str) -> None:
        payload = self.read_json()
        artifact_ref = payload.get("artifact_ref") or {}
        if not isinstance(artifact_ref, dict):
            error_response(self, "artifact_ref must be an object", status=400)
            return
        kind = artifact_ref.get("kind") or payload.get("kind")
        scene_id = artifact_ref.get("item_id") or payload.get("scene_id")
        if kind not in {ArtifactKind.SCENES.value, ArtifactKind.SCENE_SCRIPT.value}:
            error_response(
                self,
                "Only scenes and scene_script selective regeneration is available",
                status=400,
            )
            return
        if not scene_id:
            error_response(self, "scene_id is required", status=400)
            return

        try:
            artifact_kind = ArtifactKind(kind)
            ensure_editor_artifact_unlocked(
                topic,
                ArtifactRef(artifact_kind, item_id=str(scene_id)),
            )
            service = SelectiveRegenerationService()
            if artifact_kind == ArtifactKind.SCENES:
                revision = service.regenerate_scene(
                    topic,
                    str(scene_id),
                    mock=payload.get("mock") is True,
                )
            else:
                revision = service.regenerate_scene_script(
                    topic,
                    str(scene_id),
                    mock=payload.get("mock") is True,
                )
        except EditorLockConflict as exc:
            error_response(self, str(exc), status=409)
            return
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, {"revision": revision.to_dict()})

    def handle_export_post(self, topic: str) -> None:
        payload = self.read_json()
        try:
            if payload.get("type") == "video_package":
                result = VideoPackageService().build(topic)
            else:
                result = ExportService().export_final_script(
                    topic,
                    export_format=str(payload.get("format") or "txt"),
                    target=str(payload.get("target") or "approved"),
                    revision_id=optional_str(
                        payload.get("revision_id") or payload.get("revision")
                    ),
                )
        except (CoreValidationError, ValueError, TypeError) as exc:
            error_response(self, str(exc), status=400)
            return

        json_response(self, result.to_dict())

    def serve_frontend_file(self, filename: str, content_type: str) -> None:
        path = FRONTEND_DIR / filename
        if not path.exists():
            error_response(self, "Frontend asset not found.", status=500)
            return

        text_response(self, path.read_text(encoding="utf-8"), content_type=content_type)

    def read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            return {}
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"

        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {}

        return data if isinstance(data, dict) else {}

    def validate_request(self, *, mutating: bool) -> bool:
        host = self.headers.get("Host", "")
        if not request_host_allowed(host):
            error_response(self, "Host is not allowed", status=400)
            return False
        if mutating and not request_origin_allowed(
            self.headers.get("Origin"),
            host,
        ):
            error_response(self, "Origin is not allowed", status=403)
            return False
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError):
            error_response(self, "Invalid Content-Length", status=400)
            return False
        if length < 0 or length > MAX_REQUEST_BYTES:
            error_response(self, "Request payload is too large", status=413)
            return False
        return True

    def log_message(self, format: str, *args: object) -> None:
        print(f"[ui] {self.address_string()} - {format % args}")


def request_host_allowed(host_header: str | None) -> bool:
    value = str(host_header or "").strip().lower()
    if not value:
        return False
    if value.startswith("["):
        hostname = value.split("]", 1)[0].lstrip("[")
    else:
        hostname = value.split(":", 1)[0]
    return hostname in LOCAL_HOSTS


def request_origin_allowed(
    origin_header: str | None,
    host_header: str | None = None,
) -> bool:
    if not origin_header:
        return True
    try:
        origin = urlparse(origin_header)
    except ValueError:
        return False
    if origin.scheme not in {"http", "https"} or origin.hostname not in LOCAL_HOSTS:
        return False
    if host_header and not request_host_allowed(host_header):
        return False
    return True


def optional_str(value: object) -> str | None:
    if value is None:
        return None

    text = str(value).strip()
    return text or None


def optional_bool(value: object) -> bool:
    return value is True


def optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise CoreValidationError("episode must be an integer")
    if value < 0:
        raise CoreValidationError("episode must be non-negative")
    return value


def topic_summary_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 3:
        return None
    if parts[0] != "api" or parts[1] != "topics":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def topic_archive_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "archive":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def workspace_topic_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "workspace":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def quality_route_from_path(path: str, query: str = "") -> dict[str, str | None] | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "quality":
        return None
    params = parse_qs(query)
    return {
        "topic": unquote(parts[2]).strip() or None,
        "target": _first_query_value(params, "target"),
        "revision_id": _first_query_value(params, "revision_id")
        or _first_query_value(params, "revision"),
    }


def diagnostics_topic_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "diagnostics":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def job_status_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 3:
        return None
    if parts[0] != "api" or parts[1] != "jobs":
        return None
    return unquote(parts[2]).strip() or None


def job_cancel_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "jobs" or parts[3] != "cancel":
        return None
    return unquote(parts[2]).strip() or None


def artifact_route_from_path(path: str, query: str = "") -> dict[str, str | None] | None:
    parts = path.strip("/").split("/")
    if len(parts) != 6:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "artifacts":
        return None
    if parts[5] not in {"revisions", "compare", "draft", "approve", "restore", "reorder"}:
        return None
    params = parse_qs(query)
    item_id = _first_query_value(params, "item_id") or _first_query_value(params, "itemId")
    route = {
        "topic": unquote(parts[2]).strip() or None,
        "kind": unquote(parts[4]).strip() or None,
        "action": parts[5],
        "item_id": item_id,
    }
    if parts[5] == "compare":
        route["left"] = _first_query_value(params, "left") or _first_query_value(
            params,
            "left_revision_id",
        )
        route["right"] = _first_query_value(params, "right") or _first_query_value(
            params,
            "right_revision_id",
        )
    return route


def prompt_route_from_path(path: str) -> dict[str, str | None] | None:
    parts = path.strip("/").split("/")
    if len(parts) not in {5, 6}:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "prompts":
        return None
    action = "get" if len(parts) == 5 else parts[5]
    if action not in {"get", "history", "render", "restore"}:
        return None
    return {
        "topic": unquote(parts[2]).strip() or None,
        "stage": unquote(parts[4]).strip() or None,
        "action": action,
    }


def regenerate_topic_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "regenerate":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def export_topic_from_path(path: str) -> str | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics" or parts[3] != "export":
        return None
    topic = unquote(parts[2]).strip()
    return topic or None


def quality_action_route_from_path(path: str) -> dict[str, str] | None:
    parts = path.strip("/").split("/")
    if len(parts) != 4:
        return None
    if parts[0] != "api" or parts[1] != "topics":
        return None
    if parts[3] not in {"validate", "fact-check"}:
        return None
    topic = unquote(parts[2]).strip()
    if not topic:
        return None
    return {
        "topic": topic,
        "action": "fact_check" if parts[3] == "fact-check" else parts[3],
    }


def _artifact_ref(route: dict[str, str | None]) -> ArtifactRef:
    kind = route.get("kind")
    if not kind:
        raise CoreValidationError("Artifact kind is missing")
    return ArtifactRef(ArtifactKind(str(kind)), item_id=route.get("item_id"))


def _prompt_stage(route: dict[str, str | None]) -> PromptStage:
    stage = route.get("stage")
    if not stage:
        raise CoreValidationError("Prompt stage is missing")
    return PromptStage(str(stage))


def _optional_mapping(value: object) -> dict:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise CoreValidationError("editor_state must be an object")
    return value


def _first_query_value(params: dict[str, list[str]], key: str) -> str | None:
    values = params.get(key)
    if not values:
        return None
    value = values[0].strip()
    return value or None


def build_command(action: str, payload: dict) -> list[str]:
    if action == "run":
        return build_run_command(
            topic=str(payload.get("topic", "")),
            mode=str(payload.get("mode", "")),
            product=optional_str(payload.get("product")),
        )

    if action == "delete_explicit":
        return build_delete_command(
            target=str(payload.get("target", "")),
            topic=str(payload.get("topic", "")),
            artifact_path=optional_str(payload.get("path")),
            step=optional_str(payload.get("step")),
            yes=optional_bool(payload.get("yes")),
            force=optional_bool(payload.get("force")),
            dry_run=optional_bool(payload.get("dryRun")),
        )

    return build_topic_command(
        action,
        optional_str(payload.get("topic")),
        overwrite=optional_bool(payload.get("overwrite")),
    )
