"""Guard the cost of listing projects with cached summaries."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter
from types import SimpleNamespace

import pytest

from core.application.projects.project_service import ProjectService
from core.infrastructure.storage.topic_registry import save_registry
from exceptions.validation import ValidationError


CREATED_AT = "2026-08-01T00:00:00+00:00"


class _CountingJobs:
    def __init__(self) -> None:
        self.calls = 0

    def list_jobs(self) -> list:
        self.calls += 1
        return []


class _Workspace:
    def __init__(self, payload: dict | None = None, *, fail: bool = False) -> None:
        self.payload = payload or _workspace_payload()
        self.fail = fail
        self.calls = 0

    def get_workspace(self, topic_id: str, *, topic: object = None) -> object:
        del topic_id, topic
        self.calls += 1
        if self.fail:
            raise AssertionError("empty projects must not build full workspaces")
        payload = deepcopy(self.payload)
        return SimpleNamespace(to_dict=lambda: payload)


def test_100_project_listing_has_bounded_p95_and_response_size(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    topics_file = tmp_path / "topics.yaml"
    registry = {}
    for index in range(100):
        topic_id = f"project_{index:03d}"
        (data_dir / topic_id).mkdir(parents=True)
        registry[topic_id] = {
            "title": f"Project {index:03d}",
            "status": "draft",
            "created_at": CREATED_AT,
        }
    save_registry(registry, topics_file)
    workspace = _Workspace(fail=True)
    jobs = _CountingJobs()
    service = ProjectService(
        data_dir=data_dir,
        output_dir=tmp_path / "output",
        exports_dir=tmp_path / "exports",
        topics_file=topics_file,
        workspace_service=workspace,
    )
    service.job_store = jobs

    measurements: list[float] = []
    projects: list[dict] = []
    for _ in range(7):
        started = perf_counter()
        projects = service.list_projects()
        measurements.append((perf_counter() - started) * 1000)

    ordered = sorted(measurements)
    p95_ms = ordered[max(0, int(len(ordered) * 0.95) - 1)]
    assert len(projects) == 100
    assert workspace.calls == 0
    assert jobs.calls == len(measurements)
    assert p95_ms < 150, {
        "median_ms": median(measurements),
        "p95_ms": p95_ms,
        "samples_ms": measurements,
    }
    assert len(json.dumps({"projects": projects}).encode("utf-8")) < 100_000


def test_project_summary_cache_survives_restart_and_invalidates_nested_state(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topics_file = tmp_path / "topics.yaml"
    (data_dir / "demo").mkdir(parents=True)
    marker = (
        output_dir
        / "demo"
        / "text_factory"
        / "artifacts"
        / "state.marker"
    )
    marker.parent.mkdir(parents=True)
    marker.write_text("one", encoding="utf-8")
    save_registry(
        {
            "demo": {
                "title": "Demo",
                "status": "draft",
                "created_at": CREATED_AT,
            }
        },
        topics_file,
    )

    first_workspace = _Workspace(_workspace_payload(draft=True))
    first = _service(
        tmp_path,
        data_dir,
        output_dir,
        topics_file,
        first_workspace,
    )
    initial = first.list_projects()[0]
    cached = first.list_projects()[0]
    assert initial["health"] == "DRAFTS"
    assert cached == initial
    assert first_workspace.calls == 1
    assert first.summary_cache.path("demo").is_file()

    restarted_workspace = _Workspace(_workspace_payload(draft=False))
    restarted = _service(
        tmp_path,
        data_dir,
        output_dir,
        topics_file,
        restarted_workspace,
    )
    assert restarted.list_projects()[0]["health"] == "DRAFTS"
    assert restarted_workspace.calls == 0

    marker.write_text("changed-state", encoding="utf-8")
    refreshed = restarted.list_projects()[0]
    assert refreshed["health"] == "HEALTHY"
    assert refreshed["current_stage"] == "outline"
    assert restarted_workspace.calls == 1

    restarted.summary_cache.path("demo").write_text(
        "{broken",
        encoding="utf-8",
    )
    restarted.list_projects()
    assert restarted_workspace.calls == 2


def test_cached_project_summary_scales_over_revision_and_asset_metadata(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topics_file = tmp_path / "topics.yaml"
    (data_dir / "scale_demo").mkdir(parents=True)
    artifact_root = (
        output_dir
        / "scale_demo"
        / "text_factory"
        / "artifacts"
        / "scene_scripts"
    )
    for scene_index in range(100):
        for revision_index in range(10):
            revision = (
                artifact_root
                / f"scene_{scene_index:03d}"
                / "revisions"
                / f"revision_{revision_index:03d}"
                / "revision.json"
            )
            revision.parent.mkdir(parents=True, exist_ok=True)
            revision.write_text("{}", encoding="utf-8")
    asset_root = output_dir / "scale_demo" / "visuals" / "assets"
    asset_root.mkdir(parents=True)
    for asset_index in range(500):
        (asset_root / f"asset_{asset_index:03d}.bin").write_bytes(b"asset")
    save_registry(
        {
            "scale_demo": {
                "title": "Scale Demo",
                "status": "draft",
                "created_at": CREATED_AT,
            }
        },
        topics_file,
    )
    workspace = _Workspace(_workspace_payload())
    service = _service(
        tmp_path,
        data_dir,
        output_dir,
        topics_file,
        workspace,
    )

    service.list_projects()
    measurements: list[float] = []
    project: dict = {}
    for _ in range(7):
        started = perf_counter()
        project = service.list_projects()[0]
        measurements.append((perf_counter() - started) * 1000)

    ordered = sorted(measurements)
    p95_ms = ordered[max(0, int(len(ordered) * 0.95) - 1)]
    assert workspace.calls == 1
    assert p95_ms < 2000, {
        "median_ms": median(measurements),
        "p95_ms": p95_ms,
        "samples_ms": measurements,
    }
    assert len(json.dumps(project).encode("utf-8")) < 4096


def test_project_cursor_pagination_is_compatible_and_bounded() -> None:
    projects = [
        {"topic_id": "project_c"},
        {"topic_id": "project_b"},
        {"topic_id": "project_a"},
    ]

    first = ProjectService.paginate_projects(projects, limit=2)
    assert [item["topic_id"] for item in first["projects"]] == [
        "project_c",
        "project_b",
    ]
    assert first["pagination"] == {
        "total": 3,
        "returned": 2,
        "limit": 2,
        "cursor": None,
        "next_cursor": "project_b",
        "has_more": True,
    }
    second = ProjectService.paginate_projects(
        projects,
        limit=2,
        cursor="project_b",
    )
    assert second["projects"] == [{"topic_id": "project_a"}]
    assert second["pagination"]["next_cursor"] is None

    with pytest.raises(ValidationError, match="between 1 and 100"):
        ProjectService.paginate_projects(projects, limit=101)
    with pytest.raises(ValidationError, match="not in the current result"):
        ProjectService.paginate_projects(projects, limit=2, cursor="missing")


def _service(
    tmp_path: Path,
    data_dir: Path,
    output_dir: Path,
    topics_file: Path,
    workspace: _Workspace,
) -> ProjectService:
    service = ProjectService(
        data_dir=data_dir,
        output_dir=output_dir,
        exports_dir=tmp_path / "exports",
        topics_file=topics_file,
        workspace_service=workspace,
    )
    service.job_store = _CountingJobs()
    return service


def _workspace_payload(*, draft: bool = False) -> dict:
    return {
        "artifact_summaries": [
            {
                "draft_exists": draft,
                "draft_stale": False,
                "approval_stale": False,
            }
        ],
        "validation_summary": {
            "available": True,
            "stale": False,
            "valid": True,
        },
        "final_script": {
            "summary": {
                "approved_revision_id": None,
                "available": False,
            }
        },
        "scene_scripts": [],
        "scenes": {"scenes": []},
        "outline": {"summary": {"available": True}},
    }
