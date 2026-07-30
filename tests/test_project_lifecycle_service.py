import pytest

from core.application.topic.project_lifecycle_service import ProjectLifecycleService
from core.application.topic.lifecycle import validate_topic_lifecycle
from core.infrastructure.storage.topic_registry import register_topic
from exceptions.validation import ValidationError


def test_project_lifecycle_service_creates_slugged_project(isolated_env):
    service = ProjectLifecycleService()

    project = service.create_project("My New Topic", title="My New Topic")

    assert project.id == "my_new_topic"
    assert project.title == "My New Topic"
    assert project.status == "draft"
    assert project.to_dict()["is_archived"] is False
    assert (isolated_env["data_dir"] / "my_new_topic" / "topic.yaml").exists()
    assert service.open_project("my_new_topic").title == "My New Topic"
    assert [item.id for item in service.list_projects()] == ["my_new_topic"]


def test_project_lifecycle_service_archives_project(temp_topics_file):
    register_topic("demo", title="Demo", status="ready")

    project = ProjectLifecycleService().archive_project("demo")

    assert project.status == "archived"
    assert project.to_dict()["is_archived"] is True
    with pytest.raises(ValidationError, match="cannot start REAL initial run"):
        validate_topic_lifecycle("demo", mock=False)


def test_project_lifecycle_service_restores_archived_project(temp_topics_file):
    register_topic("demo", title="Demo", status="archived")

    project = ProjectLifecycleService().restore_project("demo")

    assert project.status == "draft"


def test_project_lifecycle_service_renames_project(isolated_env, tmp_path):
    output_dir = tmp_path / "output"
    service = ProjectLifecycleService(
        data_dir=isolated_env["data_dir"],
        output_dir=output_dir,
    )
    service.create_project("old_name", title="Old title")
    (output_dir / "old_name").mkdir(parents=True)

    project = service.rename_project("old_name", "new_name", title="New title")

    assert project.id == "new_name"
    assert project.title == "New title"
    assert not (isolated_env["data_dir"] / "old_name").exists()
    assert (isolated_env["data_dir"] / "new_name" / "topic.yaml").is_file()
    assert (output_dir / "new_name").is_dir()
