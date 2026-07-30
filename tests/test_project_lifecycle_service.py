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
