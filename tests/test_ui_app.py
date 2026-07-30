import io
import json
from pathlib import Path

import pytest

from core.pipeline.registry.step_registry import (
    pipeline_producer_step_names,
    supported_pipeline_products,
)
from core.pipeline.registry.products import DEFAULT_PRODUCT
from ui.backend.command_builder import (
    build_delete_command,
    build_run_command,
    build_topic_command,
)
from ui.backend.routes import (
    artifact_route_from_path,
    build_command,
    diagnostics_topic_from_path,
    export_topic_from_path,
    job_cancel_from_path,
    job_status_from_path,
    quality_route_from_path,
    quality_action_route_from_path,
    prompt_route_from_path,
    regenerate_topic_from_path,
    topic_archive_from_path,
    topic_summary_from_path,
    workspace_topic_from_path,
)
from ui.backend.contract import build_ui_contract
from ui.backend.validation import ValidationError
from ui.core import command_builder as desktop_commands
import ui.backend.routes as routes_module
from core.application.artifacts.editor_lock_service import EditorLockConflict


def test_ui_contract_uses_pipeline_registry():
    contract = build_ui_contract()

    assert tuple(contract["products"]) == supported_pipeline_products()
    assert contract["products"][0] == DEFAULT_PRODUCT
    assert tuple(contract["delete_steps"]) == pipeline_producer_step_names()
    assert "generate_outline" in contract["delete_steps"]
    assert "generate_scenes" in contract["delete_steps"]
    assert "generate_scene_scripts" in contract["delete_steps"]
    assert "assemble_script" in contract["delete_steps"]
    assert "generate_text" not in contract["delete_steps"]
    assert "GET /api/topics" in contract["editor_routes"]
    assert "POST /api/topics" in contract["editor_routes"]
    assert "GET /api/topics/{topic}" in contract["editor_routes"]
    assert "POST /api/topics/{topic}/archive" in contract["editor_routes"]
    assert "GET /api/topics/{topic}/workspace" in contract["editor_routes"]
    assert "PUT /api/topics/{topic}/prompts/{stage}" in contract["editor_routes"]
    assert "POST /api/topics/{topic}/regenerate" in contract["editor_routes"]
    assert "GET /api/topics/{topic}/quality" in contract["editor_routes"]
    assert "POST /api/topics/{topic}/validate" in contract["editor_routes"]
    assert "POST /api/topics/{topic}/fact-check" in contract["editor_routes"]
    assert "GET /api/topics/{topic}/diagnostics" in contract["editor_routes"]
    assert "POST /api/topics/{topic}/export" in contract["editor_routes"]
    assert "POST /api/jobs" in contract["editor_routes"]
    assert "GET /api/jobs" in contract["editor_routes"]
    assert "GET /api/jobs/{job_id}" in contract["editor_routes"]
    assert "POST /api/jobs/{job_id}/cancel" in contract["editor_routes"]
    assert "GET /api/topics/{topic}/artifacts/{kind}/compare" in contract["editor_routes"]
    assert (
        "PUT /api/topics/{topic}/artifacts/{kind}/draft"
        in contract["editor_routes"]
    )
    assert (
        "POST /api/topics/{topic}/artifacts/scenes/reorder"
        in contract["editor_routes"]
    )


def test_backend_builders_accept_text_factory_steps():
    command = build_delete_command(
        "step",
        "demo_topic",
        step="generate_outline",
        dry_run=True,
    )

    assert command[-3:] == ["--step", "generate_outline", "--dry-run"]


def test_backend_builders_reject_stale_generate_text_step():
    with pytest.raises(ValidationError):
        build_delete_command(
            "step",
            "demo_topic",
            step="generate_text",
            dry_run=True,
        )


def test_backend_run_products_follow_pipeline_registry():
    command = build_run_command("demo_topic", "dry-run", "etsy")

    assert command[-4:] == ["--dry-run", "--mock", "--product", "etsy"]

    text_command = build_run_command("demo_topic", "mock", DEFAULT_PRODUCT)
    assert text_command[-2:] == ["--product", "text"]


def test_desktop_command_builder_uses_same_contract():
    assert desktop_commands.PRODUCTS == supported_pipeline_products()
    assert desktop_commands.STEPS == pipeline_producer_step_names()
    assert "generate_text" not in desktop_commands.STEPS


def test_topic_delete_uses_explicit_confirmed_delete_contract():
    desktop = desktop_commands.topic_delete("demo_topic")
    backend = build_delete_command("topic", "demo_topic", yes=True)

    assert desktop.args[-4:] == ["delete", "topic", "demo_topic", "--yes"]
    assert backend[-4:] == ["delete", "topic", "demo_topic", "--yes"]


def test_generic_backend_delete_action_is_rejected():
    with pytest.raises(ValidationError):
        build_topic_command("delete", "demo_topic")

    explicit = build_command(
        "delete_explicit",
        {"target": "topic", "topic": "demo_topic", "yes": True},
    )
    assert explicit[-4:] == ["delete", "topic", "demo_topic", "--yes"]


def test_workspace_route_contract_extracts_topic_id():
    assert workspace_topic_from_path("/api/topics/demo_topic/workspace") == "demo_topic"
    assert workspace_topic_from_path("/api/topics/demo%2Dtopic/workspace") == "demo-topic"
    assert workspace_topic_from_path("/api/topics") is None
    assert workspace_topic_from_path("/api/topics/demo_topic/status") is None


def test_project_lifecycle_route_contract_extracts_topic_id():
    assert topic_summary_from_path("/api/topics/demo_topic") == "demo_topic"
    assert topic_summary_from_path("/api/topics/demo_topic/workspace") is None
    assert topic_archive_from_path("/api/topics/demo_topic/archive") == "demo_topic"
    assert topic_archive_from_path("/api/topics/demo_topic/delete") is None


def test_artifact_editor_route_contract_extracts_ref_and_action():
    assert artifact_route_from_path(
        "/api/topics/demo/artifacts/outline/revisions"
    ) == {
        "topic": "demo",
        "kind": "outline",
        "action": "revisions",
        "item_id": None,
    }
    assert artifact_route_from_path(
        "/api/topics/demo/artifacts/scene_script/draft",
        "item_id=scene_004",
    ) == {
        "topic": "demo",
        "kind": "scene_script",
        "action": "draft",
        "item_id": "scene_004",
    }
    assert artifact_route_from_path(
        "/api/topics/demo/artifacts/outline/compare",
        "left=rev_001&right=rev_002",
    ) == {
        "topic": "demo",
        "kind": "outline",
        "action": "compare",
        "item_id": None,
        "left": "rev_001",
        "right": "rev_002",
    }
    assert artifact_route_from_path(
        "/api/topics/demo/artifacts/scenes/reorder"
    ) == {
        "topic": "demo",
        "kind": "scenes",
        "action": "reorder",
        "item_id": None,
    }
    assert artifact_route_from_path("/api/topics/demo/artifacts/outline/delete") is None


def test_artifact_draft_lock_conflict_returns_http_409(monkeypatch):
    def locked(*args, **kwargs):
        raise EditorLockConflict("locked")

    monkeypatch.setattr(routes_module, "ensure_editor_artifact_unlocked", locked)
    handler = _FakeHandler(
        {
            "base_revision_id": "rev_001",
            "base_sha256": "sha",
            "content": {},
        }
    )

    routes_module.UIHandler.handle_artifact_draft_put(
        handler,
        {
            "topic": "demo",
            "kind": "outline",
            "action": "draft",
            "item_id": None,
        },
    )

    assert handler.status == 409
    assert json.loads(handler.wfile.getvalue())["error"] == "locked"


def test_regenerate_route_accepts_scene_kind(monkeypatch):
    calls = {}

    class FakeRevision:
        def to_dict(self):
            return {"revision_id": "rev_scene_001"}

    class FakeSelectiveRegenerationService:
        def regenerate_scene(self, topic, scene_id, *, mock=False):
            calls["regenerate_scene"] = {
                "topic": topic,
                "scene_id": scene_id,
                "mock": mock,
            }
            return FakeRevision()

    def unlocked(topic, artifact_ref):
        calls["lock"] = {
            "topic": topic,
            "kind": artifact_ref.kind,
            "item_id": artifact_ref.item_id,
        }

    monkeypatch.setattr(
        routes_module,
        "SelectiveRegenerationService",
        FakeSelectiveRegenerationService,
    )
    monkeypatch.setattr(routes_module, "ensure_editor_artifact_unlocked", unlocked)
    handler = _FakeHandler(
        {
            "artifact_ref": {"kind": "scenes", "item_id": "scene_001"},
            "mock": True,
        }
    )

    routes_module.UIHandler.handle_regenerate_post(handler, "demo")

    assert handler.status == 200
    assert json.loads(handler.wfile.getvalue())["revision"]["revision_id"] == "rev_scene_001"
    assert calls["lock"] == {
        "topic": "demo",
        "kind": routes_module.ArtifactKind.SCENES,
        "item_id": "scene_001",
    }
    assert calls["regenerate_scene"] == {
        "topic": "demo",
        "scene_id": "scene_001",
        "mock": True,
    }


def test_quality_route_contract_extracts_topic_and_target():
    assert quality_route_from_path("/api/topics/demo/quality") == {
        "topic": "demo",
        "target": None,
        "revision_id": None,
    }
    assert quality_route_from_path(
        "/api/topics/demo/quality",
        "target=revision&revision_id=rev_001",
    ) == {
        "topic": "demo",
        "target": "revision",
        "revision_id": "rev_001",
    }
    assert quality_route_from_path("/api/topics/demo/reports") is None


def test_quality_action_route_contract_extracts_topic_and_action():
    assert quality_action_route_from_path("/api/topics/demo/validate") == {
        "topic": "demo",
        "action": "validate",
    }
    assert quality_action_route_from_path("/api/topics/demo/fact-check") == {
        "topic": "demo",
        "action": "fact_check",
    }
    assert quality_action_route_from_path("/api/topics/demo/quality") is None


def test_diagnostics_route_contract_extracts_topic_id():
    assert diagnostics_topic_from_path("/api/topics/demo/diagnostics") == "demo"
    assert diagnostics_topic_from_path("/api/topics/demo/reports") is None


def test_job_route_contract_extracts_status_and_cancel_targets():
    assert job_status_from_path("/api/jobs/job_abc123") == "job_abc123"
    assert job_status_from_path("/api/jobs") is None
    assert job_cancel_from_path("/api/jobs/job_abc123/cancel") == "job_abc123"
    assert job_cancel_from_path("/api/jobs/job_abc123") is None


def test_prompt_editor_route_contract_extracts_stage_and_action():
    assert prompt_route_from_path("/api/topics/demo/prompts/outline") == {
        "topic": "demo",
        "stage": "outline",
        "action": "get",
    }
    assert prompt_route_from_path("/api/topics/demo/prompts/scene_script/render") == {
        "topic": "demo",
        "stage": "scene_script",
        "action": "render",
    }
    assert prompt_route_from_path("/api/topics/demo/prompts/outline/delete") is None


def test_regenerate_route_contract_extracts_topic_id():
    assert regenerate_topic_from_path("/api/topics/demo_topic/regenerate") == "demo_topic"
    assert regenerate_topic_from_path("/api/topics/demo_topic/run") is None


def test_export_route_contract_extracts_topic_id():
    assert export_topic_from_path("/api/topics/demo_topic/export") == "demo_topic"
    assert export_topic_from_path("/api/topics/demo_topic/run") is None


def test_desktop_doctor_command_matches_cli_contract():
    assert desktop_commands.environment_doctor().args[-1] == "doctor"


def test_frontend_does_not_embed_delete_step_contract():
    source = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    html = Path("ui/frontend/index.html").read_text(encoding="utf-8")

    assert "generate_text" not in source
    assert "const deleteSteps = [" not in source
    assert '<option value="video">' not in html
    assert '<option value="etsy">' not in html
    assert 'action: "delete_explicit"' in source
    assert 'target: "topic"' in source
    assert "yes: true" in source
    assert "Validate Config is not available" not in source
    assert 'requestJson("/api/topics"' in source
    assert "/archive" in source


def test_frontend_uses_editor_service_routes():
    source = Path("ui/frontend/app.js").read_text(encoding="utf-8")
    html = Path("ui/frontend/index.html").read_text(encoding="utf-8")

    assert 'id="workspacePanelTitle"' in html
    assert 'id="promptSystemTemplate"' in html
    assert 'id="artifactDraftText"' in html
    assert 'id="sceneOrderInput"' in html
    assert 'id="artifactComparePreview"' in html
    assert 'id="qualityPreview"' in html
    assert 'id="validateFinalScriptButton"' in html
    assert 'id="factCheckFinalScriptButton"' in html
    assert 'id="diagnosticsPreview"' in html
    assert 'id="exportFinalScriptButton"' in html
    assert "/workspace" in source
    assert "/api/jobs" in source
    assert "/cancel" in source
    assert "/diagnostics" in source
    assert "/export" in source
    assert "/quality" in source
    assert 'const endpoint = action === "fact_check" ? "fact-check" : "validate"' in source
    assert "fact-check" in source
    assert "/prompts/" in source
    assert "/artifacts/" in source
    assert 'artifactRoute("compare")' in source
    assert 'artifactRoute("reorder")' in source
    assert "scene_ids: sceneIds" in source
    assert "/regenerate" in source
    assert "Regenerate is available for scenes and scene_script." in source
    assert "artifact_ref: { kind: artifactKindSelect.value" in source
    assert '<details class="report-details">' in html
    assert '<summary>Report details</summary>' in html


class _FakeHandler:
    def __init__(self, payload):
        self.payload = payload
        self.status = None
        self.headers = {}
        self.wfile = io.BytesIO()

    def read_json(self):
        return self.payload

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.headers[key] = value

    def end_headers(self):
        return None
