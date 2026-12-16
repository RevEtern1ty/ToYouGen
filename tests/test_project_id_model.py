"""Verify stable project identifiers across title changes and collisions."""

from __future__ import annotations

import re

from core.application.projects.project_ids import ProjectIdAllocator
from core.application.projects.project_service import ProjectService


def _service(tmp_path):
    data_dir = tmp_path / "projects"
    output_dir = tmp_path / "outputs"
    exports_dir = tmp_path / "exports"
    return ProjectService(
        data_dir=data_dir,
        output_dir=output_dir,
        exports_dir=exports_dir,
        topics_file=data_dir / "topics.yaml",
    )


def test_project_ids_are_automatic_short_opaque_and_unique(tmp_path):
    service = _service(tmp_path)
    first = service.create_project(title="First video", context="Evidence")
    second = service.create_project(title="First video", context="Evidence")

    assert re.fullmatch(r"prj_[0-9a-f]{8}", first["topic_id"])
    assert re.fullmatch(r"prj_[0-9a-f]{8}", second["topic_id"])
    assert first["topic_id"] != second["topic_id"]


def test_rename_keeps_internal_project_id(tmp_path):
    service = _service(tmp_path)
    created = service.create_project(title="Original", context="Evidence")

    renamed = service.rename_project(created["topic_id"], title="Renamed")

    assert renamed["topic_id"] == created["topic_id"]
    assert renamed["title"] == "Renamed"


def test_duplicate_allocates_new_id_without_user_input(tmp_path):
    service = _service(tmp_path)
    created = service.create_project(title="Original", context="Evidence")

    duplicated = service.duplicate_project(
        created["topic_id"],
        title="Original - Copy",
    )

    assert duplicated["topic_id"] != created["topic_id"]
    assert re.fullmatch(r"prj_[0-9a-f]{8}", duplicated["topic_id"])
    assert duplicated["title"] == "Original - Copy"


def test_legacy_project_ids_remain_supported(tmp_path):
    service = _service(tmp_path)

    created = service.create_project(
        topic_id="123",
        title="Legacy project",
        context="Evidence",
    )

    assert created["topic_id"] == "123"
    assert service.list_projects()[0]["title"] == "Legacy project"


def test_allocator_never_reissues_ledger_id_after_project_deletion(
    tmp_path,
    monkeypatch,
):
    data_dir = tmp_path / "projects"
    topics_file = data_dir / "topics.yaml"
    allocator = ProjectIdAllocator(data_dir=data_dir, topics_file=topics_file)
    values = iter(("11111111", "11111111", "22222222"))
    monkeypatch.setattr(
        "core.application.projects.project_ids.secrets.token_hex",
        lambda _size: next(values),
    )

    first = allocator.allocate()
    second = allocator.allocate()

    assert first == "prj_11111111"
    assert second == "prj_22222222"
