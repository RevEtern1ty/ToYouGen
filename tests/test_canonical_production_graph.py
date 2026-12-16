"""Check that production actions share one dependency graph."""

from __future__ import annotations

import ast
import json
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

from cli.commands.production_commands import handle_production
from cli.parser import build_parser
from core.application.jobs import GenerationJobApplication
from core.application.production import (
    ProductionCommandService,
)
from core.domain.config.generation_config import GenerationConfig
from core.domain.production_spec import EffectiveProjectSpec, EffectiveRenderSpec
from core.domain.rendering import RenderRequest
from ui.backend.production_handler import ProductionHandler


class _Workspace:
    def __init__(self, root: Path) -> None:
        self.data_dir = root / "data"
        self.output_dir = root / "output"

    def get_workspace(self, topic_id: str):
        return SimpleNamespace(
            to_dict=lambda: {
                "schema_version": 1,
                "topic_id": topic_id,
                "state": "fixture",
            }
        )


class _Rendering:
    def effective_spec(self, topic_id: str, payload: dict) -> dict:
        assert payload == {}
        return {"topic_id": topic_id, "spec_sha256": "b" * 64}

    def get_workspace(self, topic_id: str) -> dict:
        return {"topic": topic_id, "readiness": {"ready": False}}

    def preview_plan(self, topic_id: str, payload: dict) -> dict:
        return {"topic": topic_id, "request": payload, "plan_id": "fixture"}

    def start(self, topic_id: str, payload: dict) -> dict:
        return {"topic": topic_id, "request": payload, "job_id": "fixture"}

    def cancel(self, topic_id: str, job_id: str) -> dict:
        return {"topic": topic_id, "job_id": job_id, "status": "cancelling"}

    def log(self, topic_id: str, job_id: str) -> dict:
        return {"topic": topic_id, "job_id": job_id, "log": "fixture"}


class _Exports:
    def readiness(self, topic_id: str) -> dict:
        return {"topic_id": topic_id, "status": "NOT_READY", "blockers": []}

    def list_exports(self, topic_id: str) -> dict:
        return {"topic_id": topic_id, "exports": []}

    def create_export(
        self,
        topic_id: str,
        *,
        export_id: str | None,
        quality_override: dict | None,
    ) -> dict:
        return {
            "topic_id": topic_id,
            "export_id": export_id,
            "quality_override": quality_override,
            "manifest": {"schema_version": 1, "files_sha256": "c" * 64},
        }

    def get_export(self, topic_id: str, export_id: str) -> dict:
        return {"topic_id": topic_id, "export_id": export_id}


def _service(tmp_path: Path) -> ProductionCommandService:
    return ProductionCommandService(
        workspace=_Workspace(tmp_path),
        jobs=SimpleNamespace(
            job_service=SimpleNamespace(list_jobs=lambda **_kwargs: []),
        ),
        rendering=_Rendering(),
        exports=_Exports(),
        sources=SimpleNamespace(
            list_sources=lambda topic_id: {
                "topic_id": topic_id,
                "sources": [],
            }
        ),
    )


def test_effective_specs_are_deterministic_and_revisionable() -> None:
    config = GenerationConfig.from_dict({})
    project = EffectiveProjectSpec.from_config("demo", config)
    same = EffectiveProjectSpec.from_config("demo", GenerationConfig.from_dict({}))
    request = RenderRequest(topic="demo", motion_preset="slow_zoom")
    render = EffectiveRenderSpec.from_request(
        project,
        request,
        max_duration_sec=600,
    )

    assert project.spec_sha256 == same.spec_sha256
    assert project.to_dict()["config"]["video"]["max_duration_sec"] == 600
    assert render.project_spec_sha256 == project.spec_sha256
    assert render.to_dict()["request"]["motion_preset"] == "slow_zoom"
    changed = EffectiveRenderSpec.from_request(
        project,
        RenderRequest(topic="demo", motion_preset="static"),
        max_duration_sec=600,
    )
    assert changed.spec_sha256 != render.spec_sha256


def test_generation_jobs_capture_effective_project_spec(tmp_path: Path) -> None:
    application = GenerationJobApplication(
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
    )

    job = application.submit_assembly("demo", auto_start=False)

    captured = job.metadata["effective_project_spec"]
    assert captured["topic_id"] == "demo"
    assert captured["config"]["video"]["max_duration_sec"] == 600
    assert len(captured["spec_sha256"]) == 64


def test_cli_and_http_use_the_same_snapshot_command(tmp_path: Path) -> None:
    service = _service(tmp_path)
    written: list[str] = []
    args = Namespace(production_cmd="inspect", topic="demo")

    assert handle_production(args, service=service, writer=written.append) == 0
    http_payload, status = ProductionHandler(service).execute(
        "production_snapshot",
        topic_id="demo",
        params={"topic_id": "demo"},
        body_loader=lambda: {},
    )

    assert status == 200
    assert json.loads(written[0]) == http_payload
    assert http_payload["application_graph"] == "browser_application_v1"
    assert http_payload["effective_project_spec"]["spec_sha256"]
    assert [stage["key"] for stage in http_payload["workflow"]["stages"]] == [
        "project",
        "research",
        "write",
        "review",
        "produce",
        "render",
        "deliver",
    ]


def test_cli_and_http_export_adapters_preserve_manifest(tmp_path: Path) -> None:
    service = _service(tmp_path)
    written: list[str] = []
    args = Namespace(
        production_cmd="export",
        topic="demo",
        export_id="export_fixture",
        quality_override_json=None,
    )

    assert handle_production(args, service=service, writer=written.append) == 0
    http_payload, status = ProductionHandler(service).execute(
        "export_create",
        topic_id="demo",
        params={"topic_id": "demo"},
        body_loader=lambda: {"export_id": "export_fixture"},
    )

    assert status == 201
    assert json.loads(written[0]) == http_payload
    assert http_payload["manifest"]["files_sha256"] == "c" * 64


def test_production_cli_contract_is_explicit() -> None:
    parser = build_parser()

    inspected = parser.parse_args(["production", "inspect", "demo"])
    planned = parser.parse_args(
        ["production", "render-plan", "demo", "--request-json", "{}"]
    )
    exported = parser.parse_args(
        ["production", "export", "demo", "--export-id", "export_one"]
    )

    assert (inspected.command, inspected.production_cmd) == (
        "production",
        "inspect",
    )
    assert planned.production_cmd == "render-plan"
    assert exported.export_id == "export_one"


def test_canonical_layers_do_not_import_legacy_pipeline_or_tk() -> None:
    forbidden = ("core.pipeline", "ui.core", "ui.views", "ui.widgets")
    paths = [
        Path("core/application/production/command_service.py"),
        Path("core/application/config/effective_spec_service.py"),
        Path("ui/backend/production_handler.py"),
        Path("ui/backend/workspace_api.py"),
    ]
    imported: list[str] = []
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)

    assert not any(
        name == prefix or name.startswith(prefix + ".")
        for name in imported
        for prefix in forbidden
    )
