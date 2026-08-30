from __future__ import annotations

import io
import json
import threading
import time
import wave
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from core.application.assets import ManualAssetService
from core.application.assets.manual_asset_service import ASSET_KINDS
from core.application.export import FirstVideoExportService
from core.application.jobs import GenerationJobApplication
from core.application.projects import ProjectService
from core.application.prompts import (
    PromptTemplateService,
    PromptWorkspaceService,
)
from core.application.workspace import TopicWorkspaceService
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.topic_registry import get_topic, register_topic
from ui.backend.routes import UIHandler
from ui.backend.workspace_api import WorkspaceApi


TOPIC_ID = "browser_demo"


@pytest.fixture
def browser_runtime(tmp_path: Path) -> dict:
    runtime = _build_browser_runtime(tmp_path)
    with _serve_browser_runtime(runtime["router"]) as base_url:
        yield {**runtime, "base_url": base_url}


def _build_browser_runtime(root: Path) -> dict:
    data_dir = root / "data"
    output_dir = root / "output"
    exports_dir = root / "exports"
    topics_file = root / "topics.yaml"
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

    return {
        "root": root,
        "data_dir": data_dir,
        "output_dir": output_dir,
        "exports_dir": exports_dir,
        "topics_file": topics_file,
        "workspace": workspace,
        "assets": assets,
        "exports": exports,
        "router": router,
    }


@contextmanager
def _serve_browser_runtime(router: WorkspaceApi):
    class TestHandler(UIHandler):
        workspace_api_factory = staticmethod(lambda: router)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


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


def test_asset_import_rejects_invalid_media_without_partial_files(
    browser_runtime: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url = browser_runtime["base_url"]
    _create_project(base_url)

    status, invalid_extension = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"plain text",
        {"kind": "thumbnail", "filename": "thumbnail.txt"},
    )
    assert status == 400
    assert invalid_extension["error"]["code"] == "VALIDATION_ERROR"

    status, invalid_signature = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"not a png",
        {"kind": "thumbnail", "filename": "thumbnail.png"},
    )
    assert status == 400
    assert invalid_signature["error"]["code"] == "VALIDATION_ERROR"

    monkeypatch.setitem(ASSET_KINDS["thumbnail"], "max_bytes", 8)
    status, oversized = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"\x89PNG\r\n\x1a\nx",
        {"kind": "thumbnail", "filename": "oversized.png"},
    )
    assert status == 400
    assert oversized["error"]["code"] == "VALIDATION_ERROR"

    status, inactive_scene = _http_binary(
        base_url,
        f"/api/topics/{TOPIC_ID}/assets/import",
        b"\x89PNG\r\n\x1a\n",
        {
            "kind": "scene_image",
            "scene_id": "scene_999",
            "filename": "inactive.png",
        },
    )
    assert status == 404
    assert inactive_scene["error"]["code"] == "NOT_FOUND"

    asset_root = (
        browser_runtime["output_dir"]
        / TOPIC_ID
        / "text_factory"
        / "manual_assets"
    )
    assert not (asset_root / "index.json").exists()
    assert not [path for path in asset_root.rglob("*") if path.is_file()]


def test_complete_browser_backend_first_video_workflow(
    browser_runtime: dict,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_url = browser_runtime["base_url"]

    status, project = _create_project(base_url)
    assert status == 201
    assert project["topic_id"] == TOPIC_ID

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
    assert status == 400
    assert premature["error"]["code"] == "VALIDATION_ERROR"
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
    assert _wait_for_job(base_url, validation_job)["status"] == "SUCCEEDED"
    assert _wait_for_job(base_url, fact_job)["status"] == "SUCCEEDED"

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

    status, readiness = _http_json(
        base_url,
        "GET",
        f"/api/topics/{TOPIC_ID}/export/readiness",
    )
    assert status == 200
    assert readiness["status"] in {"READY", "READY_WITH_WARNINGS"}
    assert not readiness["missing_required"]
    readiness_by_key = {
        check["key"]: check["status"] for check in readiness["checks"]
    }
    assert readiness_by_key["audio.readable"] == "READY"
    assert readiness_by_key["audio.duration"] == "READY"
    assert readiness_by_key["script.placeholders"] == "READY"

    export_service = browser_runtime["exports"]
    original_build = export_service._build

    def interrupt_export(root: Path, *args: object, **kwargs: object) -> None:
        del args, kwargs
        (root / "partial.txt").write_text("partial", encoding="utf-8")
        raise OSError("simulated interrupted export")

    monkeypatch.setattr(export_service, "_build", interrupt_export)
    status, interrupted = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/exports",
        {"export_id": "interrupted"},
    )
    assert status == 500
    assert interrupted["error"]["code"] == "INTERNAL_ERROR"
    interrupted_root = (
        browser_runtime["exports_dir"] / TOPIC_ID / "interrupted"
    )
    assert not interrupted_root.exists()
    assert not list(
        interrupted_root.parent.glob(".interrupted.publish-*")
    )
    monkeypatch.setattr(export_service, "_build", original_build)

    status, exported = _http_json(
        base_url,
        "POST",
        f"/api/topics/{TOPIC_ID}/exports",
        {"export_id": "first_video"},
    )
    assert status == 201
    export_root = browser_runtime["exports_dir"] / TOPIC_ID / "first_video"
    required = {
        "manifest.json",
        "script/final_script.txt",
        "script/final_script.md",
        "script/scenes.json",
        "prompts/active_prompt_revisions.json",
        "quality/validation_report.json",
        "quality/fact_check_report.json",
        "audio/README.txt",
        "visuals/README.txt",
        "visuals/scene_manifest.json",
        "subtitles/subtitles.srt",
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
    assert all(".." not in path for path in manifest["included_files"])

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

    restarted_runtime = _build_browser_runtime(browser_runtime["root"])
    with _serve_browser_runtime(restarted_runtime["router"]) as restarted_url:
        status, restarted_workspace = _http_json(
            restarted_url,
            "GET",
            f"/api/topics/{TOPIC_ID}/workspace",
        )
        assert status == 200
        assert restarted_workspace["final_script"]["final_script"] == (
            unapproved_draft
        )
        assert restarted_workspace["final_script"]["summary"][
            "approved_revision_id"
        ] == final_revision
        status, restarted_exports = _http_json(
            restarted_url,
            "GET",
            f"/api/topics/{TOPIC_ID}/exports",
        )
        assert status == 200
        assert [item["export_id"] for item in restarted_exports["exports"]] == [
            "first_video"
        ]
        status, restarted_assets = _http_json(
            restarted_url,
            "GET",
            f"/api/topics/{TOPIC_ID}/assets",
        )
        assert status == 200
        assert restarted_assets["assets"]


def test_frontend_mvp_route_and_state_contract() -> None:
    index = Path("ui/frontend/index.html").read_text(encoding="utf-8")
    app = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    state = Path("ui/frontend/state.js").read_text(encoding="utf-8")
    views = Path("ui/frontend/views.js").read_text(encoding="utf-8")
    routes = Path("ui/backend/workspace_api.py").read_text(encoding="utf-8")

    assert 'type="module" src="/frontend/app.js"' in index
    assert "project-dialog" in index
    assert "assembly-dialog" in index
    for view in (
        "context",
        "prompts",
        "outline",
        "scenes",
        "scripts",
        "final",
        "quality",
        "history",
        "jobs",
        "export",
        "settings",
    ):
        assert f'["{view}",' in state
    assert "beforeunload" in app
    assert "rememberedProject && !rememberedProject.error" in app
    assert "setInterval(() => void pollJobs(), 1000)" in app
    assert "guardUnsaved()" in app
    assert "subprocess" not in app
    assert '"asset_import"' in routes
    assert '"export_create"' in routes
    assert '"generate_scenes"' in routes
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
