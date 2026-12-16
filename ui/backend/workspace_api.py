"""Translate browser editing requests into workspace operations."""

from __future__ import annotations

import json
import mimetypes
import re
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import parse_qs, unquote, urlparse

from core.application.assets import ManualAssetService, StagedUpload, stage_upload
from core.application.artifacts import ArtifactHistoryService
from core.application.audio import AudioWorkflowService
from core.application.export import FirstVideoExportService
from core.domain.export_readiness import ExportReadinessError
from core.application.projects import ProjectService
from core.application.rendering import RenderWorkflowService
from core.application.prompts import PromptWorkspaceService
from core.application.sources import MAX_SOURCE_BYTES, SourceService
from core.application.topic.validation import validate_topic_id
from core.application.visuals import VisualWorkflowService
from core.application.workspace import (
    ArtifactCompareService,
    TopicWorkspaceService,
)
from core.application.jobs import GenerationJobApplication
from core.application.jobs import ResourceScheduler
from core.application.operator import (
    BackupService,
    DiagnosticsService,
    OperatorSettingsService,
    ProviderQualificationService,
    ReleaseService,
    StoragePolicyService,
    OperatorLogService,
    RecoveryService,
)
from core.application.pagination import paginate_records
from core.application.production import ProductionCommandService
from core.application.repurpose import RepurposeCommandService
from core.application.workspace.artifact_editor import artifact_ref_from_api
from core.application.workspace.dtos import (
    ApprovalRequest,
    DraftSaveRequest,
)
from core.domain.artifacts.errors import ArtifactConflictError
from exceptions.validation import ValidationError
from core.infrastructure.storage.paths import RUNTIME_ROOT
from core.infrastructure.storage.repurpose_store import RepurposeStore
from core.version import release_metadata
from ui.backend.response import (
    json_response,
    structured_error_response,
    write_file_response,
    write_response,
)
from ui.backend.production_handler import PRODUCTION_ACTIONS, ProductionHandler
from ui.backend.repurpose_handler import REPURPOSE_ACTIONS, RepurposeHandler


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
    _route("GET", r"/api/operator/health", "operator_health"),
    _route("GET", r"/api/operator/diagnostics", "operator_diagnostics"),
    _route("POST", r"/api/operator/media-tools/detect", "operator_media_detect"),
    _route("POST", r"/api/operator/media-tools/browse", "operator_media_browse"),
    _route("POST", r"/api/operator/migrate", "operator_migrate"),
    _route("GET", r"/api/operator/logs", "operator_logs"),
    _route("POST", r"/api/operator/support-bundle", "operator_support_bundle"),
    _route("GET", r"/api/operator/settings", "operator_settings"),
    _route("PUT", r"/api/operator/settings", "operator_settings_save"),
    _route(
        "GET",
        r"/api/operator/provider-qualification",
        "operator_provider_qualification",
    ),
    _route("GET", r"/api/operator/recovery", "operator_recovery"),
    _route(
        "POST",
        r"/api/operator/recovery/action",
        "operator_recovery_action",
    ),
    _route(
        "POST",
        r"/api/operator/recovery/moves/(?P<move_id>[^/]+)/restore",
        "operator_recovery_restore",
    ),
    _route("GET", r"/api/operator/backups", "operator_backups"),
    _route("GET", r"/api/operator/storage", "operator_storage"),
    _route("POST", r"/api/operator/storage/preview", "operator_storage_preview"),
    _route("POST", r"/api/operator/storage/cleanup", "operator_storage_cleanup"),
    _route("POST", r"/api/operator/storage/pin", "operator_storage_pin"),
    _route("POST", r"/api/operator/folders/open", "operator_folder_open"),
    _route("POST", r"/api/operator/backups", "operator_backup_create"),
    _route(
        "GET",
        r"/api/operator/backups/(?P<backup_id>[^/]+)",
        "operator_backup",
    ),
    _route(
        "POST",
        r"/api/operator/backups/(?P<backup_id>[^/]+)/restore",
        "operator_backup_restore",
    ),
    _route(
        "POST",
        r"/api/operator/backups/(?P<backup_id>[^/]+)/rehearse",
        "operator_backup_rehearse",
    ),
    _route("POST", r"/api/operator/shutdown", "operator_shutdown"),
    _route("GET", r"/api/projects", "projects"),
    _route("POST", r"/api/projects", "project_create"),
    _route(
        "PUT",
        r"/api/projects/(?P<topic_id>[^/]+)/title",
        "project_rename",
    ),
    _route(
        "POST",
        r"/api/projects/(?P<topic_id>[^/]+)/duplicate",
        "project_duplicate",
    ),
    _route(
        "POST",
        r"/api/projects/(?P<topic_id>[^/]+)/archive",
        "project_archive",
    ),
    _route(
        "POST",
        r"/api/projects/(?P<topic_id>[^/]+)/unarchive",
        "project_unarchive",
    ),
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
        r"/api/topics/(?P<topic_id>[^/]+)/production",
        "production_snapshot",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose",
        "repurpose_overview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/analyze",
        "repurpose_analyze",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/knowledge",
        "repurpose_knowledge",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/knowledge",
        "repurpose_knowledge_add",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/knowledge/"
        r"(?P<knowledge_id>[^/]+)/review",
        "repurpose_knowledge_review",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/recommendations",
        "repurpose_recommendations",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/recipes",
        "repurpose_recipes",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/engine",
        "repurpose_engine",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/relations",
        "repurpose_relation_upsert",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/product-lines",
        "repurpose_product_line_create",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products",
        "repurpose_products",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products",
        "repurpose_product_create",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/bundles",
        "repurpose_bundle_create",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/collections",
        "repurpose_collections",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/collections",
        "repurpose_collection_create",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/variants/(?P<variant_id>[^/]+)/"
        r"previews/(?P<revision_id>[^/]+)/(?P<profile>[^/]+)/"
        r"(?P<page>[0-9]+)/content",
        "repurpose_preview_content",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/previews/(?P<revision_id>[^/]+)/"
        r"(?P<profile>[^/]+)/(?P<page>[0-9]+)/content",
        "repurpose_preview_content",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/exports/(?P<export_id>[^/]+)/download",
        "repurpose_export_download",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/exports",
        "repurpose_product_exports",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)",
        "repurpose_product",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)",
        "repurpose_product_update",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/variants",
        "repurpose_variant_create",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/duplicate",
        "repurpose_product_duplicate",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/validate",
        "repurpose_product_validate",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/health",
        "repurpose_product_health",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/approve",
        "repurpose_product_approve",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/preview",
        "repurpose_product_preview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/render",
        "repurpose_product_render",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/repurpose/products/"
        r"(?P<product_id>[^/]+)/export",
        "repurpose_product_export",
    ),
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
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/provider-settings",
        "provider_settings_save",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/audio", "audio"),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/profile",
        "audio_profile_save",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/generate",
        "audio_generate",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/pronunciation",
        "audio_pronunciation_save",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/pronunciation/preview",
        "audio_pronunciation_preview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/scenes/"
        r"(?P<scene_id>[^/]+)/replace",
        "audio_replace",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/scenes/"
        r"(?P<scene_id>[^/]+)/approve",
        "audio_approve",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/revisions/"
        r"(?P<revision_id>[^/]+)/content",
        "audio_revision_content",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/manifest",
        "audio_manifest",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/audio/final/content",
        "audio_final_content",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/visuals", "visuals"),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/prompts/generate",
        "visual_prompts_generate",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/scenes/"
        r"(?P<scene_id>[^/]+)/prompt",
        "visual_prompt_save",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/scenes/"
        r"(?P<scene_id>[^/]+)/prompt/preview",
        "visual_prompt_preview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/generate",
        "visual_generate",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/scenes/"
        r"(?P<scene_id>[^/]+)/slots/(?P<slot_kind>[^/]+)/import",
        "visual_import",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/scenes/"
        r"(?P<scene_id>[^/]+)/slots/(?P<slot_kind>[^/]+)/approve",
        "visual_approve",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/scenes/"
        r"(?P<scene_id>[^/]+)/slots/(?P<slot_kind>[^/]+)/detach",
        "visual_detach",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/revisions/"
        r"(?P<revision_id>[^/]+)/content",
        "visual_content",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/revisions/"
        r"(?P<revision_id>[^/]+)/preview",
        "visual_preview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/manifest",
        "visual_manifest",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/import",
        "thumbnail_import",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/generate",
        "thumbnail_generate",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/approve",
        "thumbnail_approve",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/promise-review",
        "thumbnail_promise_review",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/"
        r"(?P<revision_id>[^/]+)/content",
        "thumbnail_content",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/visuals/thumbnail/"
        r"(?P<revision_id>[^/]+)/preview",
        "thumbnail_preview",
    ),
    _route("GET", r"/api/topics/(?P<topic_id>[^/]+)/render", "render"),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/render/plan",
        "render_plan",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/render/jobs",
        "render_start",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/render/jobs/"
        r"(?P<job_id>[^/]+)/cancel",
        "render_cancel",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/render/jobs/"
        r"(?P<job_id>[^/]+)/log",
        "render_job_log",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/render/video/content",
        "render_video_current",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/render/video/"
        r"(?P<revision_id>[^/]+)/content",
        "render_video_revision",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/render/video/open",
        "render_video_open",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/render/video/folder/open",
        "render_video_folder_open",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/render/subtitles/content",
        "render_subtitle_current",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/render/subtitles/"
        r"(?P<revision_id>[^/]+)/content",
        "render_subtitle_revision",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/sources",
        "sources",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/sources/paste",
        "source_paste",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/sources/import",
        "source_import",
    ),
    _route(
        "GET",
        r"/api/topics/(?P<topic_id>[^/]+)/sources/(?P<source_id>[^/]+)",
        "source",
    ),
    _route(
        "PUT",
        r"/api/topics/(?P<topic_id>[^/]+)/sources/(?P<source_id>[^/]+)",
        "source_update",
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
        r"/api/topics/(?P<topic_id>[^/]+)/history/cleanup/preview",
        "history_cleanup_preview",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/history/cleanup",
        "history_cleanup",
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
        "DELETE",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/revisions/"
        r"(?P<revision_id>[^/]+)",
        "artifact_revision_delete",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/artifacts/"
        r"(?P<kind>[^/]+)/(?P<artifact_id>[^/]+)/revisions/"
        r"(?P<revision_id>[^/]+)/visibility",
        "artifact_revision_visibility",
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
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/content-quality",
        "content_quality_job",
    ),
    _route(
        "POST",
        r"/api/topics/(?P<topic_id>[^/]+)/editorial-review",
        "editorial_review",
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
        source_service: SourceService | None = None,
        asset_service: ManualAssetService | None = None,
        export_service: FirstVideoExportService | None = None,
        operator_settings: OperatorSettingsService | None = None,
        diagnostics_service: DiagnosticsService | None = None,
        release_service: ReleaseService | None = None,
        recovery_service: RecoveryService | None = None,
        backup_service: BackupService | None = None,
        log_service: OperatorLogService | None = None,
        storage_service: StoragePolicyService | None = None,
        provider_qualification_service: ProviderQualificationService | None = None,
        audio_service: AudioWorkflowService | None = None,
        visual_service: VisualWorkflowService | None = None,
        rendering_service: RenderWorkflowService | None = None,
        production_service: ProductionCommandService | None = None,
        repurpose_service: RepurposeCommandService | None = None,
    ) -> None:
        operator_base_dir = (
            workspace_service.data_dir.parent
            if workspace_service is not None
            else None
        )
        self.operator_settings = operator_settings or OperatorSettingsService(
            base_dir=operator_base_dir
        )
        operator_values = self.operator_settings.get_settings()["settings"]
        configured_data_dir = self.operator_settings.resolve_runtime_path(
            operator_values["data_dir"],
            "data_dir",
        )
        configured_output_dir = self.operator_settings.resolve_runtime_path(
            operator_values["output_dir"],
            "output_dir",
        )
        configured_exports_dir = self.operator_settings.resolve_runtime_path(
            operator_values["export_dir"],
            "export_dir",
        )
        self.scheduler = ResourceScheduler()
        self.workspace = workspace_service or TopicWorkspaceService(
            data_dir=configured_data_dir,
            output_dir=configured_output_dir,
        )
        self.history_cleanup = ArtifactHistoryService(
            self.workspace.editor.revision_store,
            self.workspace.editor.draft_store,
            self.workspace.editor.draft_service,
            reference_roots=(
                configured_exports_dir,
                self.workspace.output_dir / ".jobs",
            ),
        )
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
            scheduler=self.scheduler,
        )
        self.projects = project_service or ProjectService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            exports_dir=configured_exports_dir,
            workspace_service=self.workspace,
        )
        self.prompts = prompt_service or PromptWorkspaceService(
            self.workspace.prompt_service
        )
        self.sources = source_service or SourceService(
            data_dir=self.workspace.data_dir
        )
        self.assets = asset_service or ManualAssetService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
        )
        self.exports = export_service or FirstVideoExportService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            exports_dir=configured_exports_dir,
            workspace_service=self.workspace,
            project_service=self.projects,
            asset_service=self.assets,
        )
        self.audio = audio_service or AudioWorkflowService(
            workspace_service=self.workspace,
            operator_settings=self.operator_settings,
        )
        self.visuals = visual_service or VisualWorkflowService(
            workspace_service=self.workspace,
        )
        self.rendering = rendering_service or RenderWorkflowService(
            workspace_service=self.workspace,
            operator_settings=self.operator_settings,
            asset_service=self.assets,
            scheduler=self.scheduler,
        )
        self.production = production_service or ProductionCommandService(
            workspace=self.workspace,
            jobs=self.jobs,
            rendering=self.rendering,
            exports=self.exports,
            sources=self.sources,
        )
        self.production_handler = ProductionHandler(self.production)
        repurpose_store = RepurposeStore(
            output_dir=self.workspace.output_dir,
            exports_dir=configured_exports_dir,
        )
        self.repurpose = repurpose_service or RepurposeCommandService(
            workspace=self.workspace,
            jobs=self.jobs,
            store=repurpose_store,
        )
        self.repurpose_handler = RepurposeHandler(self.repurpose)
        self.diagnostics = diagnostics_service or DiagnosticsService(
            self.operator_settings
        )
        self.release = release_service or ReleaseService(self.operator_settings)
        self.recovery = recovery_service or RecoveryService(
            self.operator_settings
        )
        self.backups = backup_service or BackupService(self.operator_settings)
        self.logs = log_service or OperatorLogService(self.operator_settings)
        self.storage = storage_service or StoragePolicyService(self.operator_settings)
        self.provider_qualification = (
            provider_qualification_service
            or ProviderQualificationService(self.operator_settings)
        )

    def _production_action_handler(self) -> ProductionHandler:
        handler = getattr(self, "production_handler", None)
        if handler is not None:
            return handler
        service = object.__new__(ProductionCommandService)
        for name in ("workspace", "jobs", "rendering", "exports", "sources"):
            if hasattr(self, name):
                setattr(service, name, getattr(self, name))
        handler = ProductionHandler(service)
        self.production_handler = handler
        return handler

    def _repurpose_action_handler(self) -> RepurposeHandler:
        handler = getattr(self, "repurpose_handler", None)
        if handler is not None:
            return handler
        service = getattr(self, "repurpose", None)
        if service is None:
            service = RepurposeCommandService(
                workspace=self.workspace,
                jobs=self.jobs,
                store=RepurposeStore(output_dir=self.workspace.output_dir),
            )
            self.repurpose = service
        handler = RepurposeHandler(service)
        self.repurpose_handler = handler
        return handler

    def _repurpose_support_diagnostics(self) -> dict[str, Any]:
        """Return bounded Repurpose metadata without product/source copy or paths."""
        service = self._repurpose_action_handler().service
        try:
            topic_ids = [
                str(item["topic_id"])
                for item in self.projects.list_projects()
                if item.get("topic_id")
            ]
        except (OSError, UnicodeError, ValidationError, KeyError, TypeError):
            topic_ids = []
        try:
            jobs = [
                job
                for job in service.jobs.job_service.list_jobs()
                if job.operation.startswith("repurpose.")
            ]
        except (OSError, UnicodeError, ValidationError):
            jobs = []

        products: list[dict[str, Any]] = []
        project_errors: list[dict[str, str]] = []
        for topic_id in topic_ids:
            try:
                records = service.store.list_product_records(topic_id)
            except (OSError, UnicodeError, ValidationError) as exc:
                project_errors.append(
                    {
                        "topic_id": topic_id,
                        "error_type": type(exc).__name__,
                    }
                )
                continue
            for record in records[:100]:
                entry: dict[str, Any] = {
                    "topic_id": topic_id,
                    "product_id": record.product_id,
                    "current_revision_id": record.current_revision_id,
                    "approved_revision_id": record.approved_revision_id,
                    "family": record.family.value,
                    "export_ids": list(record.export_ids),
                }
                try:
                    revision = service.store.load_product_revision(
                        topic_id,
                        record.product_id,
                        record.current_revision_id,
                    )
                    entry.update(
                        {
                            "recipe": (
                                f"{revision.recipe_id}.v{revision.recipe_version}"
                            ),
                            "marketplace_profile": (
                                f"{revision.listing.marketplace}@"
                                f"{revision.listing.profile_version}"
                            ),
                        }
                    )
                    validation = service.store.load_validation(
                        topic_id,
                        record.product_id,
                        record.current_revision_id,
                    )
                    entry["validation"] = (
                        {
                            "valid": bool(validation.get("valid")),
                            "codes": sorted(
                                {
                                    str(issue.get("code"))
                                    for issue in validation.get("issues", [])
                                    if isinstance(issue, dict) and issue.get("code")
                                }
                            ),
                        }
                        if validation
                        else None
                    )
                    render_root = service.store.render_root(
                        topic_id,
                        record.product_id,
                        record.current_revision_id,
                    )
                    render_summaries: list[dict[str, Any]] = []
                    if render_root.is_dir():
                        for manifest_path in sorted(
                            render_root.glob("render_*/render_manifest.json")
                        )[-3:]:
                            try:
                                value = json.loads(
                                    manifest_path.read_text(encoding="utf-8")
                                )
                            except (
                                OSError,
                                UnicodeError,
                                json.JSONDecodeError,
                            ):
                                continue
                            if isinstance(value, dict):
                                render_summaries.append(
                                    {
                                        "render_id": value.get("render_id"),
                                        "renderer_version": value.get(
                                            "renderer_version"
                                        ),
                                        "profiles": value.get("profiles", []),
                                        "overflow_pages": value.get(
                                            "overflow_pages", []
                                        ),
                                    }
                                )
                    entry["renders"] = render_summaries
                except (
                    FileNotFoundError,
                    OSError,
                    UnicodeError,
                    ValidationError,
                    KeyError,
                    TypeError,
                    ValueError,
                ) as exc:
                    entry["read_error_type"] = type(exc).__name__
                entry["jobs"] = [
                    {
                        "job_id": job.job_id,
                        "operation": job.operation,
                        "status": job.status.value,
                    }
                    for job in jobs
                    if job.topic_id == topic_id
                    and job.metadata.get("product_id") == record.product_id
                ][-10:]
                products.append(entry)
        return {
            "schema_version": 1,
            "product_count": len(products),
            "products": products,
            "project_errors": project_errors,
            "content_excluded": True,
            "paths_excluded": True,
        }

    def _recovery_action(self, data: dict[str, Any]) -> dict[str, Any]:
        _reject_unknown_fields(
            data,
            {"action", "issue_id", "topic_id", "confirmation", "status"},
            "recovery action request",
        )
        action = _required_string(data, "action")
        if action == "rebuild_registry":
            return self.recovery.rebuild_registry()
        if action == "repair":
            return self.recovery.repair(_required_string(data, "issue_id"))
        if action == "detach":
            return self.recovery.detach(_required_string(data, "topic_id"))
        if action == "archive":
            return self.recovery.archive(_required_string(data, "topic_id"))
        if action == "archive_issue":
            return self.recovery.archive_issue(
                _required_string(data, "issue_id")
            )
        if action == "unarchive":
            return self.recovery.unarchive(
                _required_string(data, "topic_id"),
                status=_default_string(data, "status", "draft"),
            )
        if action == "delete_safely":
            return self.recovery.delete_safely(
                _required_string(data, "topic_id"),
                confirmation=_required_string(data, "confirmation"),
            )
        raise ValidationError(f"unknown recovery action: {action}")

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
        if route.action in {"audio_revision_content", "audio_final_content"}:
            if route.action == "audio_revision_content":
                payload, content_type = self.audio.audio_content(
                    params["topic_id"],
                    params["revision_id"],
                )
            else:
                payload, content_type = self.audio.final_content(
                    params["topic_id"]
                )
            write_response(handler, payload, content_type, 200)
            return True
        if route.action in {
            "visual_content",
            "visual_preview",
            "thumbnail_content",
            "thumbnail_preview",
        }:
            preview = route.action in {"visual_preview", "thumbnail_preview"}
            if route.action.startswith("thumbnail_"):
                payload, content_type = self.visuals.thumbnail_content(
                    params["topic_id"],
                    params["revision_id"],
                    preview=preview,
                )
            else:
                payload, content_type = self.visuals.asset_content(
                    params["topic_id"],
                    params["revision_id"],
                    preview=preview,
                )
            write_response(handler, payload, content_type, 200)
            return True
        if route.action == "repurpose_preview_content":
            service = self._repurpose_action_handler().service
            path = service.store.preview_path(
                params["topic_id"],
                params["product_id"],
                params["revision_id"],
                params["profile"],
                int(params["page"]),
                variant_id=params.get("variant_id", "default"),
            )
            write_file_response(handler, path, "image/png")
            return True
        if route.action == "repurpose_export_download":
            service = self._repurpose_action_handler().service
            root = service.store.export_root(
                params["topic_id"],
                params["product_id"],
                params["export_id"],
            )
            manifests = service.store.list_exports(
                params["topic_id"], params["product_id"]
            )
            manifest = next(
                (
                    item
                    for item in manifests
                    if item.get("export_id") == params["export_id"]
                    and item.get("product_id") == params["product_id"]
                ),
                None,
            )
            if manifest is None:
                raise FileNotFoundError("repurpose export not found")
            package = query.get("package", ["customer"])[0]
            if package not in {"customer", "marketplace"}:
                raise ValidationError("export package must be customer or marketplace")
            archive_name = (
                manifest.get("marketplace_archive", "marketplace_package.zip")
                if package == "marketplace"
                else manifest.get("customer_archive", "customer_download.zip")
            )
            if not isinstance(archive_name, str) or archive_name not in {
                "customer_download.zip",
                "marketplace_package.zip",
            }:
                raise ValidationError("invalid repurpose export archive")
            write_file_response(
                handler,
                root / archive_name,
                "application/zip",
                download_name=service.exporter.download_filename(
                    manifest,
                    package,
                ),
            )
            return True
        if route.action in {
            "render_video_current",
            "render_video_revision",
            "render_subtitle_current",
            "render_subtitle_revision",
        }:
            revision_id = params.get("revision_id")
            if route.action.startswith("render_video_"):
                path = self.rendering.video_path(
                    params["topic_id"],
                    revision_id,
                )
                write_file_response(handler, path, "video/mp4")
                return True
            else:
                payload, content_type = self.rendering.subtitle_content(
                    params["topic_id"],
                    revision_id,
                )
            write_response(handler, payload, content_type, 200)
            return True
        if route.action == "operator_shutdown":
            read_json_body(handler)
            json_response(
                handler,
                {"status": "STOPPING", "message": "Server shutdown requested."},
                status=202,
            )
            threading.Thread(
                target=handler.server.shutdown,
                daemon=True,
            ).start()
            return True
        uploads: list[StagedUpload] = []

        def binary_loader() -> StagedUpload:
            if not uploads:
                uploads.append(
                    read_binary_upload(
                        handler,
                        temp_root=self.workspace.output_dir / ".ingest",
                        max_bytes=(
                            MAX_SOURCE_BYTES
                            if route.action == "source_import"
                            else (
                                self.operator_settings.get_settings()["settings"]
                                ["max_asset_size_mb"]
                                * 1024
                                * 1024
                            )
                        ),
                    )
                )
            return uploads[0]

        try:
            result, status = self._execute(
                route.action,
                params,
                query,
                lambda: read_json_body(handler),
                binary_loader,
            )
        finally:
            for upload in uploads:
                upload.cleanup()
        json_response(handler, result, status=status)
        return True

    def _execute(
        self,
        action: str,
        params: dict[str, str],
        query: dict[str, list[str]],
        body_loader: Callable[[], dict[str, Any]],
        binary_loader: Callable[[], StagedUpload],
    ) -> tuple[dict[str, Any], int]:
        if action == "operator_health":
            return {
                "status": "READY",
                "service": "toyougen",
                "release": release_metadata(),
                "runtime_root": str(RUNTIME_ROOT),
            }, 200
        if action == "operator_diagnostics":
            return self.diagnostics.run(), 200
        if action == "operator_media_detect":
            _reject_unknown_fields(body_loader(), set(), "media tool detection request")
            return self.diagnostics.detect_media_tools(), 200
        if action == "operator_media_browse":
            _reject_unknown_fields(body_loader(), set(), "media tool browse request")
            return self.diagnostics.browse_media_tools(), 200
        if action == "operator_migrate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"confirmation"},
                "runtime migration request",
            )
            if _required_string(data, "confirmation") != "MIGRATE":
                raise ValidationError("migration confirmation must be MIGRATE")
            before = self.release.inspect()
            if before["status"] == "COMPATIBLE":
                return {
                    "migration": {
                        "status": "ALREADY_CURRENT",
                        "before": before,
                        "after": before,
                        "changed_projects": [],
                    },
                    "backup": None,
                }, 200
            backup = None
            if before["project_count"]:
                backup = self.backups.create_all_backup(include_exports=True)
            return {
                "migration": self.release.migrate(),
                "backup": backup,
            }, 200
        if action == "operator_logs":
            return self.logs.recent(), 200
        if action == "operator_support_bundle":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"include_diagnostics", "include_logs", "anonymize_paths"},
                "support bundle request",
            )
            include_diagnostics = _default_bool(
                data,
                "include_diagnostics",
                True,
            )
            diagnostics = self.diagnostics.run() if include_diagnostics else None
            if diagnostics is not None:
                diagnostics["repurpose"] = self._repurpose_support_diagnostics()
            return self.logs.export_support_bundle(
                include_diagnostics=include_diagnostics,
                include_logs=_default_bool(data, "include_logs", True),
                anonymize_paths=_default_bool(data, "anonymize_paths", True),
                diagnostics=diagnostics,
            ), 201
        if action == "operator_settings":
            return self.operator_settings.get_settings(), 200
        if action == "operator_settings_save":
            return self.operator_settings.update_settings(body_loader()), 200
        if action == "operator_folder_open":
            data = body_loader()
            _reject_unknown_fields(data, {"folder"}, "open folder request")
            return self.operator_settings.open_known_folder(
                _required_string(data, "folder")
            ), 200
        if action == "operator_provider_qualification":
            return self.provider_qualification.snapshot(), 200
        if action == "operator_recovery":
            return self.recovery.inspect(), 200
        if action == "operator_recovery_action":
            return self._recovery_action(body_loader()), 200
        if action == "operator_recovery_restore":
            return self.recovery.restore_recovery_move(params["move_id"]), 200
        if action == "operator_backups":
            return {"backups": self.backups.list_backups()}, 200
        if action == "operator_storage":
            return self.storage.inventory(), 200
        if action == "operator_storage_preview":
            return self.storage.preview(body_loader()), 200
        if action == "operator_storage_cleanup":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"plan_id", "confirmation"},
                "storage cleanup request",
            )
            return self.storage.cleanup(
                _required_string(data, "plan_id"),
                confirmation=_required_string(data, "confirmation"),
            ), 200
        if action == "operator_storage_pin":
            data = body_loader()
            _reject_unknown_fields(data, {"item_id", "pinned"}, "storage pin request")
            return self.storage.set_pin(
                _required_string(data, "item_id"),
                pinned=_default_bool(data, "pinned", True),
            ), 200
        if action == "operator_backup":
            return self.backups.inspect_backup(params["backup_id"]), 200
        if action == "operator_backup_create":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"scope", "topic_id", "include_exports"},
                "backup request",
            )
            include_exports = _default_bool(
                data,
                "include_exports",
                False,
            )
            scope = _default_string(data, "scope", "project")
            if scope == "all":
                return self.backups.create_all_backup(
                    include_exports=include_exports
                ), 201
            if scope != "project":
                raise ValidationError("backup scope must be project or all")
            return self.backups.create_project_backup(
                _required_string(data, "topic_id"),
                include_exports=include_exports,
            ), 201
        if action == "operator_backup_restore":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"source_topic_id", "target_topic_id"},
                "backup restore request",
            )
            return self.backups.restore_project(
                params["backup_id"],
                source_topic_id=_optional_string(data, "source_topic_id"),
                target_topic_id=_optional_string(data, "target_topic_id"),
            ), 201
        if action == "operator_backup_rehearse":
            data = body_loader()
            _reject_unknown_fields(data, set(), "backup rehearsal request")
            return self.backups.rehearse_restore(params["backup_id"]), 200
        if action == "projects":
            _reject_unknown_query_fields(query, {"limit", "cursor"})
            limit = _optional_bounded_query_integer(
                query,
                "limit",
                minimum=1,
                maximum=100,
            )
            cursor = _optional_query_value(query, "cursor")
            if cursor is not None:
                validate_topic_id(cursor)
            try:
                projects = self.projects.list_projects()
                registry_error = None
            except ValidationError as exc:
                projects = []
                registry_error = str(exc)
            if registry_error is None:
                page = self.projects.paginate_projects(
                    projects,
                    limit=limit,
                    cursor=cursor,
                )
            else:
                page = {
                    "projects": [],
                    "pagination": {
                        "total": 0,
                        "returned": 0,
                        "limit": None,
                        "cursor": None,
                        "next_cursor": None,
                        "has_more": False,
                    },
                }
            return {
                **page,
                "registry_error": registry_error,
            }, 200
        if action == "project_create":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "topic_id",
                    "title",
                    "context",
                    "niche",
                    "target_audience",
                    "language",
                    "style",
                    "target_duration_sec",
                },
                "project create request",
            )
            defaults = self.operator_settings.get_settings()["settings"]
            target_audience = _optional_string(data, "target_audience")
            project = self.projects.create_project(
                topic_id=_optional_string(data, "topic_id"),
                title=_required_string(data, "title"),
                context=_optional_string(
                    data,
                    "context",
                    allow_empty=False,
                ),
                niche=_optional_string(data, "niche"),
                language=_default_string(
                    data,
                    "language",
                    defaults["default_language"],
                ),
                style=_default_string(
                    data,
                    "style",
                    defaults["default_channel_style"],
                ),
                target_duration_sec=_default_integer(
                    data,
                    "target_duration_sec",
                    defaults["default_target_duration_sec"],
                    minimum=60,
                    maximum=6 * 60 * 60,
                ),
            )
            self.projects.update_provider_settings(
                project["topic_id"],
                language=_default_string(
                    data,
                    "language",
                    defaults["default_language"],
                ),
                style=_default_string(
                    data,
                    "style",
                    defaults["default_channel_style"],
                ),
                tone="serious, narrative",
                target_duration_sec=_default_integer(
                    data,
                    "target_duration_sec",
                    defaults["default_target_duration_sec"],
                    minimum=60,
                    maximum=6 * 60 * 60,
                ),
                provider=defaults["text_provider"],
                model=defaults["text_model"],
                endpoint=defaults["text_endpoint"],
                timeout_sec=defaults["text_timeout_sec"],
                temperature=0.7,
                retry_count=defaults["retry_count"],
                remote_consent=bool(
                    defaults.get("text_remote_consent_host")
                ),
                quality=(
                    {"target_audience": target_audience}
                    if target_audience is not None
                    else None
                ),
            )
            return project, 201
        if action == "project_rename":
            data = body_loader()
            _reject_unknown_fields(data, {"title"}, "project rename request")
            return self.projects.rename_project(
                params["topic_id"],
                title=_required_string(data, "title"),
            ), 200
        if action == "project_duplicate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"new_topic_id", "title"},
                "project duplicate request",
            )
            return self.projects.duplicate_project(
                params["topic_id"],
                new_topic_id=_optional_string(data, "new_topic_id"),
                title=_required_string(data, "title"),
            ), 201
        if action == "project_archive":
            return self.recovery.archive(params["topic_id"]), 200
        if action == "project_unarchive":
            data = body_loader()
            _reject_unknown_fields(data, {"status"}, "project unarchive request")
            return self.recovery.unarchive(
                params["topic_id"],
                status=_default_string(data, "status", "draft"),
            ), 200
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
            workflow = None
            if topic_id is not None:
                snapshot, _status = self._production_action_handler().execute(
                    "production_snapshot",
                    topic_id=topic_id,
                    params={"topic_id": topic_id},
                    body_loader=lambda: {},
                )
                jobs = snapshot["jobs"]
                workflow = snapshot["workflow"]
            else:
                jobs = [
                    job.to_dict()
                    for job in self.jobs.job_service.list_jobs()
                ]
            return {
                "jobs": jobs,
                "workflow": workflow,
                "scheduler": self.jobs.scheduler_snapshot(),
            }, 200
        if action == "job":
            return self.jobs.job_service.get_job(
                params["job_id"]
            ).to_dict(), 200
        if action == "job_cancel":
            job_id = params["job_id"]
            cancelled = self.jobs.job_service.request_cancellation(job_id)
            self.jobs.runner.scheduler.cancel(job_id)
            return cancelled.to_dict(), 200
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
        if action in {"render_video_open", "render_video_folder_open"}:
            data = body_loader()
            _reject_unknown_fields(data, {"revision_id"}, "rendered video open request")
            revision_id = _optional_string(data, "revision_id")
            if action == "render_video_open":
                return self.rendering.open_video(topic_id, revision_id), 200
            return self.rendering.open_video_folder(topic_id, revision_id), 200
        if action in PRODUCTION_ACTIONS:
            return self._production_action_handler().execute(
                action,
                topic_id=topic_id,
                params=params,
                body_loader=body_loader,
            )
        if action in REPURPOSE_ACTIONS:
            return self._repurpose_action_handler().execute(
                action,
                topic_id=topic_id,
                params=params,
                query=query,
                body_loader=body_loader,
            )
        if action == "workspace":
            return self.workspace.get_workspace(topic_id).to_dict(), 200
        if action == "editorial_review":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "revision_id",
                    "content_sha256",
                    "operator_id",
                    "decision",
                    "notes",
                    "checklist",
                },
                "editorial review request",
            )
            review = self.workspace.quality_service.save_editorial_review(
                topic_id,
                revision_id=_required_string(data, "revision_id"),
                content_sha256=_required_string(data, "content_sha256"),
                operator_id=_required_string(data, "operator_id"),
                decision=_required_string(data, "decision"),
                notes=_required_string(data, "notes"),
                checklist=_required_mapping_list(data, "checklist"),
            )
            return review.to_dict(), 201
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
        if action == "provider_settings_save":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "language",
                    "style",
                    "tone",
                    "target_duration_sec",
                    "provider",
                    "model",
                    "endpoint",
                    "timeout_sec",
                    "temperature",
                    "retry_count",
                    "remote_consent",
                    "quality",
                    "scene_mode",
                    "fixed_scene_count",
                    "max_scenes",
                    "tts",
                },
                "provider settings request",
            )
            return self.projects.update_provider_settings(
                topic_id,
                language=_required_string(data, "language"),
                style=_required_string(data, "style"),
                tone=_required_string(data, "tone"),
                target_duration_sec=_default_integer(
                    data,
                    "target_duration_sec",
                    1800,
                    minimum=60,
                    maximum=6 * 60 * 60,
                ),
                provider=_required_string(data, "provider"),
                model=_required_string(data, "model"),
                endpoint=_required_string(data, "endpoint"),
                timeout_sec=_default_integer(
                    data,
                    "timeout_sec",
                    30,
                    minimum=1,
                    maximum=3600,
                ),
                temperature=_required_number(data, "temperature"),
                retry_count=_default_integer(
                    data,
                    "retry_count",
                    3,
                    minimum=0,
                    maximum=10,
                ),
                remote_consent=_default_bool(
                    data,
                    "remote_consent",
                    False,
                ),
                quality=_optional_mapping(data, "quality"),
                scene_mode=_optional_string(data, "scene_mode"),
                fixed_scene_count=_optional_integer(
                    data,
                    "fixed_scene_count",
                ),
                max_scenes=_optional_integer(data, "max_scenes"),
                tts=_optional_mapping(data, "tts"),
            ), 200
        if action == "audio":
            return self.audio.get_workspace(topic_id), 200
        if action == "audio_profile_save":
            data = body_loader()
            _reject_unknown_fields(data, {"profile"}, "audio profile request")
            return {
                "profile": self.projects.update_tts_settings(
                    topic_id,
                    _required_mapping(data, "profile"),
                )
            }, 200
        if action == "audio_generate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"scene_ids", "mode"},
                "audio generation request",
            )
            scene_ids = data.get("scene_ids")
            if scene_ids is not None:
                scene_ids = _required_string_list(data, "scene_ids")
            return self.audio.generate(
                topic_id,
                scene_ids=scene_ids,
                mode=_default_string(data, "mode", "selected"),
            ), 201
        if action == "audio_pronunciation_save":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"entries"},
                "pronunciation request",
            )
            entries = data.get("entries")
            if not isinstance(entries, list) or not all(
                isinstance(item, dict) for item in entries
            ):
                raise ValidationError("entries must be a list of objects")
            return self.audio.save_pronunciation(topic_id, entries), 200
        if action == "audio_pronunciation_preview":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"text"},
                "pronunciation preview request",
            )
            return self.audio.pronunciation_preview(
                topic_id,
                _required_string(data, "text"),
            ), 200
        if action == "audio_replace":
            _reject_unknown_query_fields(query, {"filename"})
            return self.audio.replace_manual(
                topic_id,
                params["scene_id"],
                filename=_single_query_value(query, "filename"),
                audio_bytes=_upload_bytes(binary_loader()),
            ), 201
        if action == "audio_approve":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"revision_id", "approved_by"},
                "audio approval request",
            )
            return self.audio.approve(
                topic_id,
                params["scene_id"],
                _optional_string(data, "revision_id"),
                approved_by=_default_string(data, "approved_by", "workspace"),
            ), 200
        if action == "audio_manifest":
            data = body_loader()
            _reject_unknown_fields(data, set(), "audio manifest request")
            return self.audio.build_manifest(topic_id), 201
        if action == "visuals":
            return self.visuals.get_workspace(topic_id), 200
        if action == "visual_prompts_generate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"scene_ids"},
                "visual prompt generation request",
            )
            scene_ids = data.get("scene_ids")
            if scene_ids is not None:
                scene_ids = _required_string_list(data, "scene_ids")
            return self.visuals.generate_prompts(topic_id, scene_ids), 201
        if action == "visual_prompt_save":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"prompt", "updated_by"},
                "visual prompt save request",
            )
            return self.visuals.save_prompt(
                topic_id,
                params["scene_id"],
                _required_mapping(data, "prompt"),
                updated_by=_default_string(data, "updated_by", "workspace"),
            ), 201
        if action == "visual_prompt_preview":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"prompt"},
                "visual prompt preview request",
            )
            prompt = data.get("prompt")
            if prompt is not None and not isinstance(prompt, dict):
                raise ValidationError("prompt must be an object")
            return self.visuals.preview_prompt(
                topic_id,
                params["scene_id"],
                prompt,
            ), 200
        if action == "visual_generate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"scene_ids", "slot_kind", "mode", "provider"},
                "visual generation request",
            )
            scene_ids = data.get("scene_ids")
            if scene_ids is not None:
                scene_ids = _required_string_list(data, "scene_ids")
            return self.visuals.generate(
                topic_id,
                scene_ids=scene_ids,
                slot_kind=_default_string(data, "slot_kind", "primary"),
                mode=_default_string(data, "mode", "selected"),
                provider=_default_string(data, "provider", "mock"),
            ), 201
        if action == "visual_import":
            _reject_unknown_query_fields(
                query,
                {
                    "filename",
                    "license_name",
                    "license_author",
                    "license_url",
                    "license_notes",
                },
            )
            return self.visuals.import_scene_asset(
                topic_id,
                params["scene_id"],
                params["slot_kind"],
                filename=_single_query_value(query, "filename"),
                content=_upload_bytes(binary_loader()),
                license_metadata=_visual_license_from_query(query),
            ), 201
        if action == "visual_approve":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"revision_id", "approved_by"},
                "visual approval request",
            )
            return self.visuals.approve(
                topic_id,
                params["scene_id"],
                params["slot_kind"],
                _optional_string(data, "revision_id"),
                approved_by=_default_string(data, "approved_by", "workspace"),
            ), 200
        if action == "visual_detach":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"confirm_approved"},
                "visual detach request",
            )
            return self.visuals.detach(
                topic_id,
                params["scene_id"],
                params["slot_kind"],
                confirm_approved=_default_bool(
                    data,
                    "confirm_approved",
                    False,
                ),
            ), 200
        if action == "visual_manifest":
            data = body_loader()
            _reject_unknown_fields(data, set(), "visual manifest request")
            return self.visuals.build_manifest(topic_id), 201
        if action == "thumbnail_import":
            _reject_unknown_query_fields(
                query,
                {
                    "filename",
                    "prompt",
                    "license_name",
                    "license_author",
                    "license_url",
                    "license_notes",
                },
            )
            return self.visuals.import_thumbnail(
                topic_id,
                filename=_single_query_value(query, "filename"),
                content=_upload_bytes(binary_loader()),
                prompt=_optional_query_value(query, "prompt") or "",
                license_metadata=_visual_license_from_query(query),
            ), 201
        if action == "thumbnail_generate":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"prompt", "provider", "seed", "title_safe_area"},
                "thumbnail generation request",
            )
            seed = data.get("seed")
            if seed is not None and (
                isinstance(seed, bool) or not isinstance(seed, int)
            ):
                raise ValidationError("seed must be an integer or null")
            safe_area = data.get("title_safe_area")
            if safe_area is not None and not isinstance(safe_area, dict):
                raise ValidationError("title_safe_area must be an object")
            return self.visuals.generate_thumbnail(
                topic_id,
                prompt=_required_string(data, "prompt"),
                provider=_default_string(data, "provider", "mock"),
                seed=seed,
                title_safe_area=safe_area,
            ), 201
        if action == "thumbnail_approve":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"revision_id", "approved_by"},
                "thumbnail approval request",
            )
            return self.visuals.approve_thumbnail(
                topic_id,
                _optional_string(data, "revision_id"),
                approved_by=_default_string(data, "approved_by", "workspace"),
            ), 200
        if action == "thumbnail_promise_review":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "set_sha256",
                    "selected_hypothesis_id",
                    "operator_id",
                    "decision",
                    "notes",
                    "checklist",
                },
                "thumbnail promise review request",
            )
            review = self.visuals.save_thumbnail_promise_review(
                topic_id,
                set_sha256=_required_string(data, "set_sha256"),
                selected_hypothesis_id=_required_string(
                    data,
                    "selected_hypothesis_id",
                ),
                operator_id=_required_string(data, "operator_id"),
                decision=_required_string(data, "decision"),
                notes=_required_string(data, "notes"),
                checklist=_required_mapping_list(data, "checklist"),
            )
            return review.to_dict(), 201
        if action == "sources":
            return self.sources.list_sources(topic_id), 200
        if action == "source":
            return self.sources.get_source(topic_id, params["source_id"]), 200
        if action == "source_paste":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {
                    "content",
                    "title",
                    "source_date",
                    "author",
                    "url",
                    "notes",
                    "trust",
                    "enabled",
                },
                "source paste request",
            )
            return self.sources.add_paste(
                topic_id,
                content=_required_string(data, "content"),
                title=_required_string(data, "title"),
                source_date=_optional_string(data, "source_date"),
                author=_optional_string(data, "author"),
                url=_optional_string(data, "url"),
                notes=_optional_string(data, "notes", allow_empty=True),
                trust=_default_string(data, "trust", "unknown"),
                enabled=_default_bool(data, "enabled", True),
            ), 201
        if action == "source_import":
            _reject_unknown_query_fields(
                query,
                {
                    "filename",
                    "title",
                    "source_date",
                    "author",
                    "url",
                    "notes",
                    "trust",
                },
            )
            metadata = {
                key: value
                for key in (
                    "title",
                    "source_date",
                    "author",
                    "url",
                    "notes",
                    "trust",
                )
                if (value := _optional_query_value(query, key)) is not None
            }
            return self.sources.import_file(
                topic_id,
                filename=_single_query_value(query, "filename"),
                content=_upload_bytes(binary_loader(), max_bytes=MAX_SOURCE_BYTES),
                **metadata,
            ), 201
        if action == "source_update":
            return self.sources.update_source(
                topic_id,
                params["source_id"],
                body_loader(),
            ), 200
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
            history = self.prompts.list_history(
                topic_id,
                params["stage"],
            )
            page = _query_page(
                history["revisions"],
                id_field="prompt_revision_id",
                query=query,
            )
            return {
                **history,
                "revisions": page["items"],
                "pagination": page["pagination"],
            }, 200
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
            revisions = [
                revision.to_dict()
                for revision in self.outlines.list_outline_revisions(topic_id)
            ]
            page = _query_page(
                revisions,
                id_field="revision_id",
                query=query,
            )
            return {
                "revisions": page["items"],
                "pagination": page["pagination"],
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
        if action == "history_cleanup_preview":
            return self.history_cleanup.cleanup_preview(topic_id), 200
        if action == "history_cleanup":
            data = body_loader()
            _reject_unknown_fields(
                data,
                {"expected_fingerprint", "confirmation"},
                "history cleanup request",
            )
            return self.history_cleanup.clean_unused_history(
                topic_id,
                expected_fingerprint=_required_string(
                    data,
                    "expected_fingerprint",
                ),
                confirmation=_required_string(data, "confirmation"),
            ), 200
        if action in {
            "artifact_revisions",
            "artifact_revision",
            "artifact_restore",
            "artifact_revision_delete",
            "artifact_revision_visibility",
        }:
            artifact_ref = artifact_ref_from_api(
                params["kind"],
                params["artifact_id"],
            )
            if action == "artifact_revisions":
                safety = {
                    item.revision_id: item.to_dict()
                    for item in self.history_cleanup.analyze_revisions(
                        topic_id,
                        artifact_ref,
                    )
                }
                revisions = [
                    {
                        **revision.to_dict(),
                        "deletion_safety": safety.get(revision.revision_id),
                    }
                    for revision in self.workspace.editor.list_revisions(
                        topic_id,
                        artifact_ref,
                    )
                ]
                page = _query_page(
                    revisions,
                    id_field="revision_id",
                    query=query,
                )
                return {
                    "artifact_ref": artifact_ref.to_dict(),
                    "revisions": page["items"],
                    "pagination": page["pagination"],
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
            if action == "artifact_revision_delete":
                data = body_loader()
                _reject_unknown_fields(
                    data,
                    {"confirmation"},
                    "revision deletion request",
                )
                return self.history_cleanup.delete_revision(
                    topic_id,
                    artifact_ref,
                    params["revision_id"],
                    confirmation=_required_string(data, "confirmation"),
                ), 200
            if action == "artifact_revision_visibility":
                data = body_loader()
                _reject_unknown_fields(
                    data,
                    {"hidden"},
                    "revision visibility request",
                )
                return self.history_cleanup.set_hidden(
                    topic_id,
                    artifact_ref,
                    params["revision_id"],
                    hidden=_required_bool(data, "hidden"),
                ), 200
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
        if action == "assets":
            listing = self.assets.list_assets(topic_id)
            page = _query_page(
                listing["assets"],
                id_field="asset_id",
                query=query,
            )
            return {
                **listing,
                "assets": page["items"],
                "pagination": page["pagination"],
            }, 200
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
    except ExportReadinessError as exc:
        structured_error_response(
            handler,
            code="EXPORT_NOT_READY",
            message=str(exc),
            status=409,
            details={"readiness": exc.contract.to_dict()},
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
            or message.startswith("source not found:")
            or message.startswith("export not found:")
            or message.startswith("generation job not found:")
            or message.startswith("repurpose product not found:")
            or message.startswith("repurpose recipe not found:")
            or message.startswith("knowledge item not found:")
            or message.startswith("visual asset not found:")
        )
        structured_error_response(
            handler,
            code="NOT_FOUND" if not_found else "VALIDATION_ERROR",
            message=message,
            status=404 if not_found else 400,
        )
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        raise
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


def read_binary_body(
    handler: BaseHTTPRequestHandler,
    *,
    max_bytes: int = MAX_BINARY_BODY_BYTES,
) -> bytes:
    upload = read_binary_upload(
        handler,
        temp_root=RUNTIME_ROOT / ".ingest",
        max_bytes=max_bytes,
    )
    try:
        return upload.read_bytes(max_bytes=max_bytes)
    finally:
        upload.cleanup()


def read_binary_upload(
    handler: BaseHTTPRequestHandler,
    *,
    temp_root: Path,
    max_bytes: int = MAX_BINARY_BODY_BYTES,
) -> StagedUpload:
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
    if length > max_bytes:
        raise ApiError(
            "PAYLOAD_TOO_LARGE",
            f"Asset body exceeds {max_bytes} bytes",
            413,
        )
    try:
        return stage_upload(
            handler.rfile,
            content_length=length,
            max_bytes=max_bytes,
            temp_root=temp_root,
        )
    except ValidationError as exc:
        message = str(exc)
        if "insufficient disk space" in message:
            raise ApiError("INSUFFICIENT_STORAGE", message, 507) from exc
        if "exceeds" in message:
            raise ApiError("PAYLOAD_TOO_LARGE", message, 413) from exc
        raise ApiError("INVALID_REQUEST", message, 400) from exc


def _upload_bytes(
    upload: StagedUpload | bytes,
    *,
    max_bytes: int = MAX_BINARY_BODY_BYTES,
) -> bytes:
    if isinstance(upload, bytes):
        if len(upload) > max_bytes:
            raise ValidationError(f"uploaded file exceeds {max_bytes} bytes")
        return upload
    return upload.read_bytes(max_bytes=max_bytes)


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


def _optional_mapping(
    data: Mapping[str, Any],
    field_name: str,
) -> dict[str, Any] | None:
    value = data.get(field_name)
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValidationError(f"{field_name} must be an object or null")
    return dict(value)


def _required_bool(data: Mapping[str, Any], field: str) -> bool:
    value = data.get(field)
    if not isinstance(value, bool):
        raise ValidationError(f"{field} must be a boolean")
    return value


def _required_number(data: Mapping[str, Any], field: str) -> float:
    value = data.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{field} must be a number")
    return float(value)


def _optional_integer(
    data: Mapping[str, Any],
    field: str,
) -> int | None:
    value = data.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field} must be an integer or null")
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


def _required_mapping_list(
    data: Mapping[str, Any],
    field: str,
) -> list[dict[str, Any]]:
    value = data.get(field)
    if not isinstance(value, list) or not all(
        isinstance(item, Mapping) for item in value
    ):
        raise ValidationError(f"{field} must be a list of objects")
    return [dict(item) for item in value]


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


def _optional_bounded_query_integer(
    query: Mapping[str, list[str]],
    field: str,
    *,
    minimum: int,
    maximum: int,
) -> int | None:
    raw = _optional_query_value(query, field)
    if raw is None:
        return None
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValidationError(f"{field} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValidationError(
            f"{field} must be between {minimum} and {maximum}"
        )
    return value


def _query_page(
    records: list[dict[str, Any]],
    *,
    id_field: str,
    query: Mapping[str, list[str]],
) -> dict[str, Any]:
    _reject_unknown_query_fields(query, {"limit", "cursor"})
    limit = _optional_bounded_query_integer(
        query,
        "limit",
        minimum=1,
        maximum=100,
    )
    return paginate_records(
        records,
        id_field=id_field,
        limit=limit or 100,
        cursor=_optional_query_value(query, "cursor"),
    )


def _visual_license_from_query(
    query: Mapping[str, list[str]],
) -> dict[str, Any]:
    return {
        "license_name": _optional_query_value(query, "license_name") or "",
        "author": _optional_query_value(query, "license_author") or "",
        "source_url": _optional_query_value(query, "license_url") or "",
        "usage_notes": _optional_query_value(query, "license_notes") or "",
        "attribution_required": None,
        "commercial_use_allowed": None,
    }
