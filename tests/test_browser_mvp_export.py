"""Test the browser workflow through export of a first video."""

from __future__ import annotations

import io
import hashlib
import json
import os
import threading
import time
import wave
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

import pytest

from core.application.audio import AudioStore
from core.application.assets import ManualAssetService
from core.application.export import FirstVideoExportService
from core.application.jobs import GenerationJobApplication
from core.application.projects import ProjectService
from core.application.rendering import RenderStore
from core.application.prompts import (
    PromptTemplateService,
    PromptWorkspaceService,
)
from core.application.workspace import TopicWorkspaceService
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.topic_registry import get_topic, register_topic
from core.domain.rendering import (
    MediaValidationReport,
    RenderManifest,
    RenderProfile,
    RenderedVideoRevision,
    SubtitleRevision,
    SubtitleSegment,
)
from core.domain.audio import AudioManifest, AudioRevision, AudioSegment
from core.version import APP_VERSION
from ui.backend.routes import UIHandler
from ui.backend.workspace_api import MAX_JSON_BODY_BYTES, WorkspaceApi


TOPIC_ID = "browser_demo"


def _publish_validated_render(
    output_dir: Path,
    final_script_revision_id: str,
) -> bytes:
    store = RenderStore(output_dir)
    timestamp = datetime(2026, 7, 31, tzinfo=timezone.utc).isoformat()
    video_id = "video_export_fixture"
    manifest_id = "render_manifest_export_fixture"
    subtitle_id = "subtitle_export_fixture"
    plan_sha256 = hashlib.sha256(b"export render plan").hexdigest()
    video = b"validated rendered video fixture"
    video_sha256 = hashlib.sha256(video).hexdigest()
    subtitle = (
        "1\n00:00:00,000 --> 00:00:02,000\n"
        "Approved rendered narration.\n"
    ).encode("utf-8")
    subtitle_sha256 = hashlib.sha256(subtitle).hexdigest()
    text = "Approved rendered narration."
    segment = SubtitleSegment(
        sequence=1,
        scene_id="scene_export_fixture",
        start_sec=0.0,
        end_sec=2.0,
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        timing_source="scene_duration",
    )
    profile = RenderProfile()
    subtitle_revision = SubtitleRevision(
        subtitle_revision_id=subtitle_id,
        topic=TOPIC_ID,
        final_script_revision_id=final_script_revision_id,
        scene_script_revision_ids={},
        segments=(segment,),
        subtitle_format="srt",
        source_path=f"subtitles/{subtitle_id}/final.srt",
        content_sha256=subtitle_sha256,
        duration_sec=2.0,
        created_at=timestamp,
    )
    validation = MediaValidationReport(
        video_revision_id=video_id,
        output_sha256=video_sha256,
        status="passed",
        valid=True,
        errors=(),
        warnings=(),
        checks={"container": True, "video_codec": True, "audio_codec": True},
        metrics={
            "duration_sec": 2.0,
            "width": 1920,
            "height": 1080,
            "frame_rate": 30.0,
            "video_codec": "h264",
            "audio_codec": "aac",
        },
        ffprobe_version="ffprobe version export fixture",
        subtitle_revision_id=subtitle_id,
        created_at=timestamp,
    )
    revision = RenderedVideoRevision(
        video_revision_id=video_id,
        topic=TOPIC_ID,
        manifest_id=manifest_id,
        plan_sha256=plan_sha256,
        final_script_revision_id=final_script_revision_id,
        scene_revision_ids={},
        scene_script_revision_ids={},
        audio_revision_ids={},
        visual_revision_ids={},
        profile=profile,
        ffmpeg_version="ffmpeg version export fixture",
        command_manifest_path=f"revisions/{video_id}/render_manifest.json",
        output_path=f"revisions/{video_id}/final_video.mp4",
        output_sha256=video_sha256,
        duration_sec=2.0,
        width=1920,
        height=1080,
        frame_rate=30.0,
        video_codec="h264",
        audio_codec="aac",
        output_size_bytes=len(video),
        validation_state="passed",
        created_at=timestamp,
    )
    manifest = RenderManifest(
        manifest_id=manifest_id,
        topic=TOPIC_ID,
        plan_id="render_plan_export_fixture",
        plan_sha256=plan_sha256,
        final_script_revision_id=final_script_revision_id,
        scene_revision_ids={},
        scene_script_revision_ids={},
        audio_revision_ids={},
        visual_revision_ids={},
        profile=profile,
        ffmpeg_version="ffmpeg version export fixture",
        commands=(("ffmpeg", "-i", "fixture", "final_video.mp4"),),
        stage_timings_sec={"final_assembly": 0.1},
        temporary_files=(),
        output_path=revision.output_path,
        output_sha256=video_sha256,
        duration_sec=2.0,
        width=1920,
        height=1080,
        frame_rate=30.0,
        video_codec="h264",
        audio_codec="aac",
        output_size_bytes=len(video),
        validation_state="passed",
        subtitle_revision_id=subtitle_id,
        rendered_video_revision_id=video_id,
        exit_code=0,
        status="succeeded",
        created_at=timestamp,
        completed_at=timestamp,
    )
    source_video = output_dir / "validated-render-fixture.mp4"
    source_subtitle = output_dir / "validated-render-fixture.srt"
    source_video.parent.mkdir(parents=True, exist_ok=True)
    source_video.write_bytes(video)
    source_subtitle.write_bytes(subtitle)
    store.publish_result(
        job_id="render_job_export_fixture",
        source_video_path=source_video,
        source_subtitle_path=source_subtitle,
        video_revision=revision,
        subtitle_revision=subtitle_revision,
        validation=validation,
        manifest=manifest,
    )
    return video


def test_export_rejects_render_bound_to_an_outdated_script(tmp_path: Path) -> None:
    output_dir = tmp_path / "output"
    _publish_validated_render(output_dir, "revision_old")
    service = object.__new__(FirstVideoExportService)
    service.renders = RenderStore(output_dir)

    assert service._current_validated_render(
        TOPIC_ID,
        "revision_old",
    ) is not None
    assert service._current_validated_render(
        TOPIC_ID,
        "revision_new",
    ) is None


def test_export_includes_versioned_audio_manifest_and_files(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    (data_dir / TOPIC_ID).mkdir(parents=True)
    store = AudioStore(data_dir=data_dir, output_dir=output_dir)
    audio_bytes = b"approved scene audio"
    audio_sha256 = hashlib.sha256(audio_bytes).hexdigest()
    text = "Approved narration."
    text_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    fingerprint = hashlib.sha256(b"request").hexdigest()
    revision_id = "audio_export_fixture"
    relative, _, _ = store.new_revision_paths(
        TOPIC_ID,
        "scene_export_fixture",
        revision_id,
        "wav",
    )
    revision = AudioRevision(
        audio_revision_id=revision_id,
        topic=TOPIC_ID,
        final_script_revision_id="revision_final",
        scene_id="scene_export_fixture",
        scene_script_revision_id="revision_scene_script",
        text_sha256=text_sha256,
        request_fingerprint=fingerprint,
        provider="manual",
        model="local-test",
        voice="fixture",
        voice_settings={},
        request_id=None,
        duration_sec=2.0,
        audio_format="wav",
        sample_rate_hz=22050,
        channels=1,
        audio_sha256=audio_sha256,
        generation_time_sec=0.0,
        cost_metadata={},
        source_type="manual",
        state="draft",
        source_path=relative,
        alignment=None,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    store.publish_revision(revision, audio_bytes)
    final_bytes = b"concatenated approved audio"
    final_relative = "final/audio_export_fixture.aac"
    final_path = output_dir / TOPIC_ID / "text_factory" / "audio" / final_relative
    final_path.parent.mkdir(parents=True, exist_ok=True)
    final_path.write_bytes(final_bytes)
    segment = AudioSegment(
        scene_id="scene_export_fixture",
        audio_revision_id=revision_id,
        text=text,
        text_sha256=text_sha256,
        start_sec=0.0,
        end_sec=2.0,
        duration_sec=2.0,
        audio_path=relative,
    )
    manifest = AudioManifest(
        topic=TOPIC_ID,
        final_script_revision_id="revision_final",
        segments=(segment,),
        total_duration_sec=2.0,
        output_format="aac",
        sample_rate_hz=22050,
        channels=1,
        concatenated_path=final_relative,
        concatenated_sha256=hashlib.sha256(final_bytes).hexdigest(),
        created_at=datetime.now(timezone.utc).isoformat(),
        manifest_id="audio_manifest_export_fixture",
    )
    store.save_manifest(manifest)
    service = object.__new__(FirstVideoExportService)
    service.output_dir = output_dir
    service.audio = store
    export_root = tmp_path / "export"

    service._write_audio_assets(export_root, TOPIC_ID, manifest.to_dict())

    exported = json.loads(
        (export_root / "audio" / "audio_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert exported["manifest_id"] == manifest.manifest_id
    assert exported["exported_concatenated_path"] == "audio/final_audio.aac"
    assert exported["segments"][0]["audio_sha256"] == audio_sha256
    assert (export_root / "audio" / "final_audio.aac").read_bytes() == final_bytes
    assert (
        export_root
        / exported["segments"][0]["exported_path"]
    ).read_bytes() == audio_bytes


@pytest.fixture
def browser_runtime(tmp_path: Path) -> dict:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    exports_dir = tmp_path / "exports"
    topics_file = tmp_path / "topics.yaml"
    prompt_templates = PromptTemplateService(
        PromptTemplateStore(
            data_dir=data_dir,
            output_dir=output_dir,
        )
    )
    workspace = TopicWorkspaceService(
        data_dir=data_dir,
        output_dir=output_dir,
        topic_loader=lambda topic_id: get_topic(topic_id, topics_file),
        prompt_service=prompt_templates,
    )
    projects = ProjectService(
        data_dir=data_dir,
        output_dir=output_dir,
        exports_dir=exports_dir,
        topics_file=topics_file,
        workspace_service=workspace,
    )
    assets = ManualAssetService(
        data_dir=data_dir,
        output_dir=output_dir,
        workspace_service=workspace,
    )
    exports = FirstVideoExportService(
        data_dir=data_dir,
        output_dir=output_dir,
        exports_dir=exports_dir,
        workspace_service=workspace,
        project_service=projects,
        asset_service=assets,
    )
    jobs = GenerationJobApplication(
        data_dir=data_dir,
        output_dir=output_dir,
    )
    router = WorkspaceApi(
        workspace,
        job_application=jobs,
        project_service=projects,
        prompt_service=PromptWorkspaceService(prompt_templates),
        asset_service=assets,
        export_service=exports,
    )

    class TestHandler(UIHandler):
        workspace_api_factory = staticmethod(lambda: router)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield {
            "base_url": f"http://{host}:{port}",
            "data_dir": data_dir,
            "output_dir": output_dir,
            "exports_dir": exports_dir,
            "topics_file": topics_file,
            "workspace": workspace,
            "router": router,
        }
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_browser_api_errors_are_structured(browser_runtime: dict) -> None:
    base_url = browser_runtime["base_url"]

    status, method_error = _http_json(
        base_url,
        "PATCH",
        "/api/projects",
        {},
    )
    assert status == 405
    assert method_error["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert method_error["error"]["details"]["allowed_methods"] == [
        "GET",
        "POST",
    ]

    status, missing_error = _http_json(
        base_url,
        "GET",
        "/api/does-not-exist",
    )
    assert status == 404
    assert missing_error["error"]["code"] == "NOT_FOUND"

    status, size_error = _http_json(
        base_url,
        "POST",
        "/api/projects",
        {"topic_id": "x" * (MAX_JSON_BODY_BYTES + 1)},
    )
    assert status == 413
    assert size_error["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_project_api_exposes_optional_cursor_pagination(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    for topic_id in ("page_one", "page_two"):
        status, _ = _http_json(
            base_url,
            "POST",
            "/api/projects",
            {
                "topic_id": topic_id,
                "title": topic_id.replace("_", " ").title(),
                "context": "Local pagination fixture.",
            },
        )
        assert status == 201

    status, first = _http_json(
        base_url,
        "GET",
        "/api/projects?limit=1",
    )
    assert status == 200
    assert len(first["projects"]) == 1
    assert first["pagination"]["total"] == 2
    assert first["pagination"]["returned"] == 1
    assert first["pagination"]["has_more"] is True
    cursor = first["pagination"]["next_cursor"]

    status, second = _http_json(
        base_url,
        "GET",
        f"/api/projects?limit=1&cursor={cursor}",
    )
    assert status == 200
    assert len(second["projects"]) == 1
    assert second["pagination"]["has_more"] is False
    assert second["projects"][0]["topic_id"] != first["projects"][0]["topic_id"]

    status, invalid = _http_json(
        base_url,
        "GET",
        "/api/projects?limit=101",
    )
    assert status == 400
    assert invalid["error"]["code"] == "VALIDATION_ERROR"


def test_browser_api_rejects_cross_origin_legacy_commands(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    body = json.dumps(
        {
            "action": "delete_explicit",
            "target": "topic",
            "topic": TOPIC_ID,
            "yes": True,
        }
    ).encode("utf-8")
    plain_request = Request(
        f"{base_url}/api/command",
        data=body,
        method="POST",
        headers={"Content-Type": "text/plain"},
    )
    status, media_error = _read_response(plain_request)
    assert status == 415
    assert media_error["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"

    cross_origin = Request(
        f"{base_url}/api/command",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Origin": "https://attacker.example",
            "Sec-Fetch-Site": "cross-site",
        },
    )
    status, origin_error = _read_response(cross_origin)
    assert status == 403
    assert origin_error["error"]["code"] == "FORBIDDEN_ORIGIN"
    assert not (browser_runtime["data_dir"] / TOPIC_ID).exists()


def test_browser_api_rejects_non_loopback_host_and_sets_security_headers(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    invalid_host = Request(
        f"{base_url}/api/projects",
        method="GET",
        headers={"Host": "attacker.example"},
    )
    status, host_error = _read_response(invalid_host)
    assert status == 400
    assert host_error["error"]["code"] == "INVALID_HOST"

    with urlopen(f"{base_url}/", timeout=10) as response:
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert "frame-ancestors 'none'" in response.headers[
            "Content-Security-Policy"
        ]
    with urlopen(f"{base_url}/api/projects", timeout=10) as response:
        assert response.headers["Cache-Control"] == "no-store"


def test_operator_api_settings_backup_and_recovery_are_local(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    status, health = _http_json(base_url, "GET", "/api/operator/health")
    assert status == 200
    assert health["status"] == "READY"
    assert health["release"]["version"] == APP_VERSION

    status, logs = _http_json(base_url, "GET", "/api/operator/logs")
    assert status == 200
    assert logs["redacted"] is True
    status, support = _http_json(
        base_url,
        "POST",
        "/api/operator/support-bundle",
        {},
    )
    assert status == 201
    assert support["contains_secrets"] is False
    assert Path(support["path"]).is_file()
    with ZipFile(support["path"]) as archive:
        support_diagnostics = json.loads(
            archive.read("diagnostics.json").decode("utf-8")
        )
    assert support_diagnostics["repurpose"]["content_excluded"] is True
    assert support_diagnostics["repurpose"]["paths_excluded"] is True
    assert isinstance(support_diagnostics["repurpose"]["products"], list)

    status, initial = _http_json(base_url, "GET", "/api/operator/settings")
    assert status == 200
    assert initial["secret_store"]["protected"] is (os.name == "nt")
    assert initial["provider_privacy"]["scope"] == "OFFLINE"
    status, qualification = _http_json(
        base_url,
        "GET",
        "/api/operator/provider-qualification",
    )
    assert status == 200
    assert qualification["live_calls_automatic"] is False
    assert qualification["providers"][0]["state"] == "QUALIFIED"
    assert initial["initialized"] is False
    assert Path(initial["resolved_paths"]["data_dir"]) == (
        browser_runtime["data_dir"]
    )

    status, rejected_migration = _http_json(
        base_url,
        "POST",
        "/api/operator/migrate",
        {"confirmation": "yes"},
    )
    assert status == 400
    assert rejected_migration["error"]["code"] == "VALIDATION_ERROR"
    status, migrated = _http_json(
        base_url,
        "POST",
        "/api/operator/migrate",
        {"confirmation": "MIGRATE"},
    )
    assert status == 200
    assert migrated["migration"]["status"] == "MIGRATED"
    assert migrated["migration"]["after"]["status"] == "COMPATIBLE"
    assert migrated["backup"] is None
    status, current = _http_json(
        base_url,
        "POST",
        "/api/operator/migrate",
        {"confirmation": "MIGRATE"},
    )
    assert status == 200
    assert current["migration"]["status"] == "ALREADY_CURRENT"
    assert current["backup"] is None

    status, saved = _http_json(
        base_url,
        "PUT",
        "/api/operator/settings",
        {
            "application_port": 8877,
            "portable_secret_store_consent": os.name != "nt",
            "secrets": {"text_api_key": "operator-secret"},
        },
    )
    assert status == 200
    assert saved["secret_status"]["text_api_key"] is True
    assert "operator-secret" not in json.dumps(saved)

    status, _ = _create_project(base_url)
    assert status == 201
    status, backup = _http_json(
        base_url,
        "POST",
        "/api/operator/backups",
        {"scope": "project", "topic_id": TOPIC_ID},
    )
    assert status == 201
    assert backup["checksum_verified"] is True

    status, moved = _http_json(
        base_url,
        "POST",
        "/api/operator/recovery/action",
        {
            "action": "delete_safely",
            "topic_id": TOPIC_ID,
            "confirmation": TOPIC_ID,
        },
    )
    assert status == 200
    status, restored = _http_json(
        base_url,
        "POST",
        f"/api/operator/recovery/moves/{moved['move_id']}/restore",
        {},
    )
    assert status == 200
    assert restored["restored_registry_entry"] is True
    status, projects = _http_json(base_url, "GET", "/api/projects")
    assert status == 200
    assert [project["topic_id"] for project in projects["projects"]] == [
        TOPIC_ID
    ]


def test_project_context_prompt_conflicts_and_safe_asset_import(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    _create_project(base_url)
    status, context = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/context",
    )
    assert status == 200
    assert context["word_count"] > 0

    status, saved = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/context",
        {
            "content": context["content"] + "\nA second source line.",
            "expected_content_sha256": context["content_sha256"],
        },
    )
    assert status == 200
    status, conflict = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/context",
        {
            "content": "Stale write.",
            "expected_content_sha256": context["content_sha256"],
        },
    )
    assert status == 409
    assert conflict["error"]["code"] == "ARTIFACT_CONFLICT"
    assert saved["content"].endswith("A second source line.\n")

    status, prompt = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/prompts/outline",
    )
    assert status == 200
    active = prompt["active"]
    status, edited = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/prompts/outline",
        {
            "name": "Browser outline",
            "description": active["description"],
            "system_template": active["system_template"],
            "user_template": active["user_template"] + "\nKeep a clear arc.",
            "variable_schema": active["variable_schema"],
            "expected_content_sha256": active["content_sha256"],
        },
    )
    assert status == 201
    assert edited["active"]["scope"] == "topic"
    status, preview = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/prompts/outline/preview",
        {"variables": _prompt_variables(edited["active"]["variable_schema"])},
    )
    assert status == 200
    assert "Keep a clear arc." in preview["user_text"]

    status, unsafe = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"\x89PNG\r\n\x1a\npayload",
        {
            "kind": "scene_image",
            "scene_id": "scene_001",
            "filename": "../escape.png",
        },
    )
    assert status == 400
    assert unsafe["error"]["code"] == "VALIDATION_ERROR"
    assert not (browser_runtime["output_dir"] / "escape.png").exists()

    status, missing_scene = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"\x89PNG\r\n\x1a\npayload",
        {
            "kind": "scene_image",
            "scene_id": "scene_999",
            "filename": "orphan.png",
        },
    )
    assert status == 404
    assert missing_scene["error"]["code"] == "NOT_FOUND"

    export_marker = (
        browser_runtime["exports_dir"] / TOPIC_ID / "old_export" / "manifest.json"
    )
    export_marker.parent.mkdir(parents=True)
    export_marker.write_text("{}", encoding="utf-8")
    status, deleted = _http_json(
        base_url,
        "DELETE",
        f"/api/projects/{TOPIC_ID}",
        {"confirmation": TOPIC_ID},
    )
    assert status == 200
    assert {"data", "exports"} <= set(deleted["deleted_roots"])
    assert not export_marker.parent.parent.exists()

    register_topic(
        "stale_reference",
        title="Stale Reference",
        status="draft",
        topics_file=browser_runtime["topics_file"],
    )
    status, projects = _http_json(base_url, "GET", "/api/projects")
    assert status == 200
    stale = next(
        project
        for project in projects["projects"]
        if project["topic_id"] == "stale_reference"
    )
    assert stale["error"] == "Project data directory is missing."


def test_empty_project_production_snapshot_is_truthful(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    status, _project = _create_project(base_url)
    assert status == 201

    status, snapshot = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/production",
    )

    assert status == 200
    stages = {item["key"]: item for item in snapshot["workflow"]["stages"]}
    assert stages["write"]["state"] == "NOT_STARTED"
    assert stages["review"]["state"] == "BLOCKED"
    assert stages["produce"]["state"] == "BLOCKED"
    assert stages["render"]["state"] == "BLOCKED"
    assert stages["deliver"]["state"] == "BLOCKED"
    assert snapshot["jobs"] == []

    status, jobs = _http_json(
        base_url,
        "GET",
        f"/api/jobs?topic_id={TOPIC_ID}",
    )
    assert status == 200
    assert jobs["workflow"] == snapshot["workflow"]


def test_project_sources_api_is_offline_deduplicated_and_toggleable(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]
    status, _ = _create_project(base_url)
    assert status == 201

    status, pasted = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/sources/paste",
        {
            "title": "Mission notes",
            "content": "The mission launched in 2025.",
            "author": "Local researcher",
            "trust": "high",
            "enabled": True,
        },
    )
    assert status == 201
    assert pasted["source_type"] == "paste"

    status, imported = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/sources/import",
        b"# Source\n\nA local Markdown reference.",
        {"filename": "reference.md", "trust": "medium"},
    )
    assert status == 201
    assert imported["source_type"] == "markdown"

    status, duplicate = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/sources/paste",
        {
            "title": "Duplicate",
            "content": "The mission launched in 2025.",
        },
    )
    assert status == 400
    assert "duplicate source content" in duplicate["error"]["message"]

    status, disabled = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/sources/{pasted['source_id']}",
        {"enabled": False},
    )
    assert status == 200
    assert disabled["enabled"] is False

    status, sources = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/sources",
    )
    assert status == 200
    assert sources["network_crawling_enabled"] is False
    assert len(sources["sources"]) == 2

    status, detail = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/sources/{imported['source_id']}",
    )
    assert status == 200
    assert detail["content"].startswith("# Source")

    status, settings = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/provider-settings",
    )
    assert status == 200
    quality = dict(settings["quality"])
    quality.update(
        {
            "target_audience": "curious adults",
            "style_preset": "educational_explainer",
            "pacing": "fast",
        }
    )
    status, saved_settings = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/provider-settings",
        {
            "language": settings["language"],
            "style": settings["style"],
            "tone": settings["tone"],
            "target_duration_sec": settings["target_duration_sec"],
            "provider": "openai",
            "model": "gpt-5.6-sol",
            "endpoint": "https://api.openai.com/v1/responses",
            "remote_consent": True,
            "timeout_sec": settings["timeout_sec"],
            "temperature": settings["temperature"],
            "retry_count": settings["retry_count"],
            "scene_mode": "auto",
            "fixed_scene_count": None,
            "max_scenes": 24,
            "quality": quality,
        },
    )
    assert status == 200
    assert saved_settings["provider"] == "openai"
    assert saved_settings["quality"]["target_audience"] == "curious adults"
    assert saved_settings["quality"]["style_preset"] == (
        "educational_explainer"
    )
    assert saved_settings["max_scenes"] == 24


def test_complete_browser_backend_first_video_workflow(
    browser_runtime: dict,
) -> None:
    base_url = browser_runtime["base_url"]

    status, project = _create_project(base_url)
    assert status == 201
    assert project["topic_id"] == TOPIC_ID

    status, settings = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/provider-settings",
    )
    assert status == 200
    assert settings["language"] == "Russian"
    assert settings["style"] == "Umbra Scientia"
    assert settings["target_duration_sec"] == 480
    assert settings["quality"]["target_audience"] == "curious adults"

    status, workspace = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/workspace",
    )
    assert status == 200
    assert workspace["outline"]["summary"]["available"] is False

    status, prompt = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/prompts/outline",
    )
    active = prompt["active"]
    status, prompt = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/prompts/outline",
        {
            "name": "First-video outline",
            "description": active["description"],
            "system_template": active["system_template"],
            "user_template": active["user_template"] + "\nUse concise sections.",
            "variable_schema": active["variable_schema"],
            "expected_content_sha256": active["content_sha256"],
        },
    )
    assert status == 201

    outline_job = _submit_mock_job(
        base_url,
        f"/api/topics/{TOPIC_ID}/regenerate/outline",
    )
    assert _wait_for_job(base_url, outline_job)["status"] == "SUCCEEDED"
    status, outline = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/outline",
    )
    assert outline["outline"]["language"] == "Russian"
    assert outline["outline"]["style"] == "Umbra Scientia"
    assert outline["outline"]["target_duration_sec"] == 480
    content = dict(outline["outline"])
    content["title"] = "Browser First Video"
    status, saved_outline = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/outline/draft",
        {
            "content": content,
            "expected_content_sha256": outline["summary"]["content_sha256"],
        },
    )
    assert status == 200
    status, approved_outline = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/outline/approve",
        {
            "expected_current_content_sha256":
                saved_outline["current_content_sha256"]
        },
    )
    assert status == 200
    assert approved_outline["approved_revision_id"]

    scenes_job = _submit_mock_job(
        base_url,
        f"/api/topics/{TOPIC_ID}/generate/scenes",
    )
    assert _wait_for_job(base_url, scenes_job)["status"] == "SUCCEEDED"
    status, scenes = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scenes",
    )
    assert status == 200
    assert scenes["scenes"]
    first = scenes["scenes"][0]
    edited_scene = dict(first["scene"])
    edited_scene["visual_summary"] = "A browser-edited visual direction."
    status, _ = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/scenes/{first['scene_id']}/draft",
        {
            "content": edited_scene,
            "expected_content_sha256": first["summary"]["content_sha256"],
        },
    )
    assert status == 200
    order = [scene["scene_id"] for scene in reversed(scenes["scenes"])]
    status, reordered = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/scenes/reorder",
        {
            "scene_ids": order,
            "expected_scene_plan_content_sha256":
                scenes["scene_plan_content_sha256"],
        },
    )
    assert status == 200
    assert [scene["scene_id"] for scene in reordered["scenes"]] == order
    status, approved_scenes = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/scenes/approve-all",
        {},
    )
    assert status == 200
    assert approved_scenes["scene_plan_approval"]["approved_revision_id"]

    first_scene_id = order[0]
    first_script_job = _submit_mock_job(
        base_url,
        f"/api/topics/{TOPIC_ID}/regenerate/scene-scripts/{first_scene_id}",
    )
    assert _wait_for_job(base_url, first_script_job)["status"] == "SUCCEEDED"
    status, script = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/scene-scripts/{first_scene_id}",
    )
    script_content = dict(script["scene_script"])
    script_content["narration"] += (
        " This browser edit remains attached to its own revision."
    )
    status, saved_script = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/scene-scripts/{first_scene_id}/draft",
        {
            "content": script_content,
            "expected_content_sha256": script["summary"]["content_sha256"],
        },
    )
    assert status == 200
    status, _ = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/scene-scripts/{first_scene_id}/approve",
        {
            "expected_current_content_sha256":
                saved_script["current_content_sha256"]
        },
    )
    assert status == 200

    for scene_id in order[1:]:
        job_id = _submit_mock_job(
            base_url,
            f"/api/topics/{TOPIC_ID}/regenerate/scene-scripts/{scene_id}",
        )
        assert _wait_for_job(base_url, job_id)["status"] == "SUCCEEDED"
        status, generated = _http_json(
            base_url,
            "GET",
            f"/api/topics/{TOPIC_ID}/scene-scripts/{scene_id}",
        )
        status, _ = _http_json(
            base_url,
            "POST",
            f"/api/topics/{TOPIC_ID}/scene-scripts/{scene_id}/approve",
            {"revision_id": generated["summary"]["active_target_id"]},
        )
        assert status == 200

    status, assembled = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/final-script/assemble",
        {},
    )
    assert status == 201
    status, final_script = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/final-script",
    )
    edited_final = final_script["final_script"] + (
        "\nA final browser edit for the production package.\n"
    )
    status, saved_final = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/final-script/draft",
        {
            "content": edited_final,
            "expected_content_sha256":
                final_script["summary"]["content_sha256"],
        },
    )
    assert status == 200
    status, reassembled = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/final-script/assemble",
        {},
    )
    assert status == 201
    assert reassembled["draft_preserved"] is True
    status, final_after = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/final-script",
    )
    assert final_after["final_script"] == edited_final
    status, premature = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/exports",
        {"export_id": "premature"},
    )
    assert status == 409
    assert premature["error"]["code"] == "EXPORT_NOT_READY"
    assert premature["error"]["details"]["readiness"]["blockers"]
    assert not (
        browser_runtime["exports_dir"] / TOPIC_ID / "premature"
    ).exists()
    status, approved_final = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/final-script/approve",
        {
            "expected_current_content_sha256":
                saved_final["current_content_sha256"]
        },
    )
    assert status == 200
    final_revision = approved_final["approved_revision_id"]

    status, source = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/sources/paste",
        {
            "title": "Approved script evidence fixture",
            "content": edited_final,
            "author": "browser-test",
            "trust": "high",
            "enabled": True,
        },
    )
    assert status == 201, source

    validation_job = _submit_quality_job(
        base_url,
        "validate",
        final_revision,
    )
    fact_job = _submit_quality_job(
        base_url,
        "fact-check",
        final_revision,
    )
    content_job = _submit_quality_job(
        base_url,
        "content-quality",
        final_revision,
    )
    assert _wait_for_job(base_url, validation_job)["status"] == "SUCCEEDED"
    assert _wait_for_job(base_url, fact_job)["status"] == "SUCCEEDED"
    content_result = _wait_for_job(base_url, content_job)
    assert content_result["status"] == "SUCCEEDED", content_result

    status, reviewed_workspace = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/workspace",
    )
    assert status == 200
    quality_summary = reviewed_workspace["content_quality_summary"]
    dimensions = quality_summary["editorial_rubric"]["dimensions"]
    assert len(dimensions) == 14
    status, editorial_review = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/editorial-review",
        {
            "revision_id": quality_summary["revision_id"],
            "content_sha256": quality_summary["content_sha256"],
            "operator_id": "browser-test",
            "decision": "REVISIONS_REQUIRED",
            "notes": "Browser fixture records the required human review.",
            "checklist": [
                {
                    "dimension_id": item["dimension_id"],
                    "acknowledged": True,
                    "note": "Reviewed against the approved browser fixture.",
                }
                for item in dimensions
            ],
        },
    )
    assert status == 201, editorial_review
    assert editorial_review["decision"] == "REVISIONS_REQUIRED"
    assert len(editorial_review["checklist"]) == 14

    status, current_final = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/final-script",
    )
    assert status == 200
    unapproved_draft = (
        edited_final
        + "\nThis newer unapproved edit must not affect export.\n"
    )
    status, unapproved_saved = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/final-script/draft",
        {
            "content": unapproved_draft,
            "expected_content_sha256":
                current_final["summary"]["content_sha256"],
        },
    )
    assert status == 200, unapproved_saved

    status, visual_workspace = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/visuals",
    )
    assert status == 200
    event_plan = visual_workspace["visual_event_plan"]
    assert event_plan["available"] is True
    assert 5 <= event_plan["metrics"][
        "average_visual_event_cadence_sec"
    ] <= 10
    assert event_plan["metrics"]["planned_beat_coverage_rate"] == 1.0
    assert event_plan["human_review_required"] is True
    thumbnail_hypotheses = visual_workspace["thumbnail_hypotheses"]
    assert len(thumbnail_hypotheses["hypotheses"]) == 3
    status, promise_review = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/thumbnail/promise-review",
        {
            "set_sha256": thumbnail_hypotheses["set_sha256"],
            "selected_hypothesis_id": thumbnail_hypotheses["hypotheses"][0][
                "hypothesis_id"
            ],
            "operator_id": "browser-test",
            "decision": "APPROVED",
            "notes": "The selected packaging matches the approved promise.",
            "checklist": [
                {
                    "check_id": check_id,
                    "acknowledged": True,
                    "note": "Reviewed against the approved browser fixture.",
                }
                for check_id in thumbnail_hypotheses["review_checklist"]
            ],
        },
    )
    assert status == 201, promise_review
    assert promise_review["decision"] == "APPROVED"

    status, visual_prompts = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/prompts/generate",
        {"scene_ids": order},
    )
    assert status == 201
    assert len(visual_prompts["prompts"]) == len(order)
    status, generated_visuals = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/generate",
        {
            "scene_ids": order,
            "slot_kind": "primary",
            "mode": "selected",
            "provider": "mock",
        },
    )
    assert status == 201
    for asset in generated_visuals["assets"]:
        status, _ = _http_json(
            base_url,
            "POST",
            f"/api/topics/{TOPIC_ID}/visuals/scenes/"
            f"{asset['scene_id']}/slots/primary/approve",
            {
                "revision_id": asset["asset_revision_id"],
                "approved_by": "browser-test",
            },
        )
        assert status == 200
    status, generated_thumbnail = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/thumbnail/generate",
        {"prompt": "Evidence changes the story", "provider": "mock"},
    )
    assert status == 201
    thumbnail_revision = generated_thumbnail["thumbnail"][
        "thumbnail_revision_id"
    ]
    status, _ = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/thumbnail/approve",
        {"revision_id": thumbnail_revision},
    )
    assert status == 200
    status, visual_manifest = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/visuals/manifest",
        {},
    )
    assert status == 201
    assert visual_manifest["coverage_ready"] is True
    assert len(visual_manifest["assets"]) == len(order)

    for scene_id in order:
        status, imported = _http_binary(
            base_url,
            f"/api/topics/{TOPIC_ID}/assets/import",
            b"\x89PNG\r\n\x1a\n" + scene_id.encode("ascii"),
            {
                "kind": "scene_image",
                "scene_id": scene_id,
                "filename": f"{scene_id}.png",
            },
        )
        assert status == 201
        assert imported["readable"] is True
    status, _ = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        _wav_bytes(),
        {"kind": "final_voiceover", "filename": "voiceover.wav"},
    )
    assert status == 201
    status, _ = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"\x89PNG\r\n\x1a\nthumbnail",
        {"kind": "thumbnail", "filename": "thumbnail.png"},
    )
    assert status == 201
    status, _ = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"1\n00:00:00,000 --> 00:00:02,000\nOpening.\n",
        {"kind": "subtitle", "filename": "captions.srt"},
    )
    assert status == 201
    status, _ = _http_json(
        base_url,
        "PUT",
        f"/api/topics/{TOPIC_ID}/export/metadata",
        {
            "title": "Browser First Video",
            "description": "A complete local first-video package.",
            "tags": ["history", "education"],
        },
    )
    assert status == 200

    rendered_video = _publish_validated_render(
        browser_runtime["output_dir"],
        final_revision,
    )

    status, readiness = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/export/readiness",
    )
    assert status == 200
    assert readiness["status"] in {"READY", "READY_WITH_WARNINGS"}, [
        (item["code"], item["message"])
        for item in readiness["blockers"]
    ]
    assert not readiness["missing_required"]
    readiness_by_key = {
        check["key"]: check["status"] for check in readiness["checks"]
    }
    assert readiness_by_key["audio.readable"] == "READY"
    assert readiness_by_key["audio.duration"] == "READY"
    assert readiness_by_key["script.placeholders"] == "READY"
    assert readiness_by_key["render.validated"] == "READY"

    export_request = {"export_id": "first_video"}
    warning_codes = [
        item["code"]
        for item in readiness["blockers"]
        if item["severity"] == "warning"
    ]
    if warning_codes:
        export_request["quality_override"] = {
            "schema_version": 1,
            "reason": "Browser test editorial review accepted all listed warnings.",
            "operator_id": "browser-test",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "blocker_codes": warning_codes,
            "revision_id": final_revision,
            "scope": "single_export",
        }
    status, exported = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/exports",
        export_request,
    )
    assert status == 201, exported
    export_root = browser_runtime["exports_dir"] / TOPIC_ID / "first_video"
    required = {
        "manifest.json",
        "script/final_script.txt",
        "script/final_script.md",
        "script/scenes.json",
        "prompts/active_prompt_revisions.json",
        "quality/validation_report.json",
        "quality/fact_check_report.json",
        "quality/content_quality_report.json",
        "audio/README.txt",
        "audio/audio_manifest.json",
        "visuals/README.txt",
        "visuals/scene_manifest.json",
        "visuals/visual_asset_manifest.json",
        "visuals/licenses.json",
        "visuals/thumbnail/thumbnail.png",
        "visuals/thumbnail/preview.png",
        "subtitles/subtitles.srt",
        "subtitles/final.srt",
        "video/final_video.mp4",
        "video/render_manifest.json",
        "video/media_validation.json",
        "metadata/youtube_metadata.json",
        "metadata/sources.json",
        "metadata/credits.txt",
        "project/topic.json",
        "project/effective_config.json",
        "project/approved_revisions.json",
    }
    existing = {
        path.relative_to(export_root).as_posix()
        for path in export_root.rglob("*")
        if path.is_file()
    }
    assert required <= existing
    effective_config = json.loads(
        (export_root / "project" / "effective_config.json").read_text(
            encoding="utf-8"
        )
    )
    assert effective_config["script"]["language"] == "Russian"
    assert effective_config["script"]["style"] == "Umbra Scientia"
    assert effective_config["script"]["target_duration_sec"] == 480
    assert (
        export_root / "script" / "final_script.txt"
    ).read_text(encoding="utf-8").strip() == edited_final.strip()
    manifest = exported["manifest"]
    assert manifest["export_id"] == "first_video"
    assert manifest["approved_revision_ids"]["final_script"] == final_revision
    assert manifest["content_hashes"]
    assert manifest["prompt_revisions"]["outline"] == (
        prompt["active"]["prompt_revision_id"]
    )
    assert manifest["publish_readiness_status"] == readiness["status"]
    assert manifest["content_quality_status"] in {"passed", "warning"}
    assert manifest["quality_gate_state"] in {
        "automatically_passed",
        "passed_with_human_override",
    }
    if warning_codes:
        assert manifest["quality_override"]["operator_id"] == "browser-test"
    assert manifest["visual_asset_manifest_id"] == visual_manifest[
        "manifest_id"
    ]
    assert manifest["rendered_video"]["video_revision_id"] == (
        "video_export_fixture"
    )
    assert manifest["rendered_video"]["final_script_revision_id"] == (
        final_revision
    )
    assert (export_root / "video" / "final_video.mp4").read_bytes() == (
        rendered_video
    )
    assert all(".." not in path for path in manifest["included_files"])
    exported_visuals = json.loads(
        (export_root / "visuals" / "visual_asset_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(exported_visuals["assets"]) == len(order)
    assert all(item["license"]["license_name"] for item in exported_visuals["assets"])

    status, reloaded = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/workspace",
    )
    assert status == 200
    assert reloaded["outline"]["summary"]["approved_revision_id"]
    assert reloaded["scenes"]["scene_plan_summary"]["approved_revision_id"]
    assert reloaded["final_script"]["final_script"] == unapproved_draft
    assert reloaded["final_script"]["summary"]["approved_revision_id"] == (
        final_revision
    )
    assert reloaded["validation_summary"]["stale"] is False
    assert reloaded["fact_check_summary"]["stale"] is False
    assert reloaded["content_quality_summary"]["stale"] is False
    assert reloaded["content_quality_summary"]["available"] is True


def test_frontend_mvp_route_and_state_contract() -> None:
    index = Path("ui/frontend/index.html").read_text(encoding="utf-8")
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    state = Path("ui/frontend/state.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    routes = Path("ui/backend/workspace_api.py").read_text(encoding="utf-8")

    assert 'type="module" src="/frontend/app.js"' in index
    assert "project-dialog" in index
    assert 'name="language"' in index
    assert 'name="style"' in index
    assert 'name="target_duration_minutes"' in index
    assert 'target_duration_sec: integerValue(' in app
    assert "assembly-dialog" in index
    for view in (
        "context",
        "sources",
        "prompts",
        "outline",
        "scenes",
        "scripts",
        "final",
        "quality",
        "audio",
        "visuals",
        "render",
        "history",
        "jobs",
        "export",
        "settings",
    ):
        assert f'{view}:' in state
    assert "beforeunload" in app
    assert "rememberedProject && !rememberedProject.error" in app
    assert 'request(topicPath(topicId, "/production"))' in app
    assert 'document.addEventListener("visibilitychange"' in app
    assert "JOB_POLL_DELAYS_MS" in app
    assert "setInterval" not in app
    assert "window.setTimeout" in app
    assert "guardUnsaved()" in app
    assert "subprocess" not in app
    assert (
        "summary.draft_content_sha256 === summary.approved_content_sha256"
        in state
    )
    assert "workflow?.stages?.find" in state
    assert 'class="workflow-stages"' in views
    assert 'aria-current="${active ? "step" : "false"}"' in views
    assert "stage.views.map" in views
    assert '"run-migration": runMigration' in app
    assert 'data-action="run-migration"' in views
    assert "/api/operator/migrate" in routes
    assert '"asset_import"' in routes
    assert '"export_create"' in routes
    assert '"generate_scenes"' in routes
    assert '"content_quality_job"' in routes
    assert "renderSources" in app
    assert "renderVisuals" in app
    assert "renderRender" in app
    assert "uploadVisual" in app
    assert '"visual_manifest"' in routes
    assert '"render_start"' in routes
    assert "analyze-content-quality" in views
    assert '"openai"' in views
    assert "job.retry_count" in views
    assert "job.result_revision_ids" in views
    assert "job.target_artifact" in views


def _create_project(base_url: str) -> tuple[int, dict]:
    return _http_json(
        base_url,
        "POST",
        "/api/projects",
        {
            "topic_id": TOPIC_ID,
            "title": "Browser Demo",
            "niche": "education",
            "target_audience": "curious adults",
            "language": "Russian",
            "style": "Umbra Scientia",
            "target_duration_sec": 480,
            "context": (
                "A verified local source describes a complete browser "
                "workflow for a first educational video."
            ),
        },
    )


def _submit_mock_job(base_url: str, path: str) -> str:
    status, job = _http_json(
        base_url,
        "POST",
        path,
        {"mock": True, "max_attempts": 1},
    )
    assert status == 202
    return job["job_id"]


def _submit_quality_job(
    base_url: str,
    operation: str,
    revision_id: str,
) -> str:
    status, job = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/{operation}",
        {
            "artifact_kind": "final_script",
            "artifact_id": "final_script",
            "revision_id": revision_id,
        },
    )
    assert status == 202
    return job["job_id"]


def _wait_for_job(base_url: str, job_id: str) -> dict:
    deadline = time.monotonic() + 10
    payload: dict = {}
    while time.monotonic() < deadline:
        status, payload = _http_json(
            base_url,
            "GET",
            f"/api/jobs/{job_id}",
        )
        assert status == 200
        if payload["status"] in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            return payload
        time.sleep(0.02)
    raise AssertionError(f"job did not finish: {payload}")


def _prompt_variables(schema: dict) -> dict:
    result = {}
    for name, definition in schema.items():
        if "default" in definition:
            result[name] = definition["default"]
            continue
        result[name] = {
            "string": "Browser demo",
            "integer": 1,
            "number": 1.0,
            "boolean": True,
            "object": {},
            "array": [],
        }[definition["type"]]
    return result


def _wav_bytes() -> bytes:
    stream = io.BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(b"\x00\x00" * 800)
    return stream.getvalue()


def _http_json(
    base_url: str,
    method: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, dict]:
    body = (
        json.dumps(payload).encode("utf-8")
        if payload is not None
        else None
    )
    request = Request(
        f"{base_url}{path}",
        data=body,
        method=method,
        headers=(
            {"Content-Type": "application/json; charset=utf-8"}
            if body is not None
            else {}
        ),
    )
    return _read_response(request)


def _http_binary(
    base_url: str,
    path: str,
    body: bytes,
    query: dict[str, str],
) -> tuple[int, dict]:
    request = Request(
        f"{base_url}{path}?{urlencode(query)}",
        data=body,
        method="POST",
        headers={"Content-Type": "application/octet-stream"},
    )
    return _read_response(request)


def _read_response(request: Request) -> tuple[int, dict]:
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        return (
            response.status,
            json.loads(response.read().decode("utf-8")),
        )
