"""Verify that runtime state survives storage round trips."""

import pytest

from core.application.delete.delete_service import delete_registry_entry
from core.infrastructure.storage import paths, topic_registry
from core.infrastructure.storage.topic_registry import (
    list_topics,
    load_registry,
    register_topic,
)
from core.service import queue_service
from exceptions.validation import ValidationError


@pytest.mark.parametrize(
    "document",
    [
        "- demo\n",
        "demo:\n  status: approved\n",
        "demo:\n  title: Demo\n  status: unknown\n",
        "demo:\n  title: Demo\n  status: approved\n  extra: true\n",
        "'../outside':\n  title: Demo\n  status: approved\n",
        "1:\n  title: Demo\n  status: approved\n",
    ],
)
def test_malformed_topic_registry_fails_closed(
    temp_topics_file,
    document,
):
    temp_topics_file.write_text(document, encoding="utf-8")

    with pytest.raises(ValidationError, match="Invalid topic registry|Invalid topic name"):
        load_registry()


@pytest.mark.parametrize(
    "document",
    [
        "topic: demo\n",
        "- demo\n- demo\n",
        "- ../outside\n",
        "- 123\n",
    ],
)
def test_malformed_queue_state_fails_closed(tmp_path, monkeypatch, document):
    queue_path = tmp_path / "data" / "queue.yaml"
    queue_path.parent.mkdir()
    queue_path.write_text(document, encoding="utf-8")
    monkeypatch.setattr(queue_service, "QUEUE_FILE", queue_path)

    with pytest.raises(ValidationError, match="Invalid queue state|Invalid topic name"):
        queue_service.load_queue()


def test_registry_and_queue_writes_are_atomic_without_temp_residue(
    tmp_path,
    monkeypatch,
    temp_topics_file,
):
    register_topic("demo", title="Demo", status="approved")
    queue_path = tmp_path / "data" / "queue.yaml"
    monkeypatch.setattr(queue_service, "QUEUE_FILE", queue_path)
    queue_service.save_queue(["demo"])

    assert list_topics()["demo"].status == "approved"
    assert queue_service.load_queue() == ["demo"]
    assert not list(temp_topics_file.parent.glob(f".{temp_topics_file.name}.*.tmp"))
    assert not list(queue_path.parent.glob(f".{queue_path.name}.*.tmp"))


def test_missing_registry_bootstraps_on_first_registration(tmp_path):
    registry_path = tmp_path / "topics.yaml"

    assert load_registry(registry_path) == {}
    assert not registry_path.exists()

    register_topic(
        "first_project",
        title="First Project",
        status="draft",
        topics_file=registry_path,
    )

    assert registry_path.is_file()
    assert load_registry(registry_path)["first_project"]["title"] == (
        "First Project"
    )


def test_runtime_store_defaults_are_workspace_absolute():
    assert topic_registry.TOPICS_FILE == paths.TOPICS_FILE
    assert queue_service.QUEUE_FILE == paths.DATA_DIR / "queue.yaml"
    assert topic_registry.TOPICS_FILE.is_absolute()
    assert queue_service.QUEUE_FILE.is_absolute()


def test_registry_delete_uses_validated_store(temp_topics_file):
    register_topic("keep", title="Keep", status="draft")
    register_topic("remove", title="Remove", status="approved")
    result = {"deleted": [], "skipped": []}

    delete_registry_entry("remove", result, dry_run=False)

    assert set(list_topics()) == {"keep"}
    assert result["deleted"] == [
        {"path": "topics.yaml:remove", "type": "registry_entry"}
    ]
