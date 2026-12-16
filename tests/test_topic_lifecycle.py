"""Verify permitted topic lifecycle transitions."""

from types import SimpleNamespace

import pytest

import core.pipeline.pipeline as pipeline
from cli.commands import queue_commands, topic_commands
from core.application.pipeline_operation import update_pipeline
from core.application.topic.lifecycle import validate_topic_lifecycle
from core.domain.config.generation_config import GenerationConfig
from core.infrastructure.storage.topic_registry import get_topic, register_topic
from core.pipeline.result import PipelineResult
from core.service import queue_service
from exceptions.validation import ValidationError


@pytest.mark.parametrize("status", ["approved", "ready"])
def test_real_initial_run_accepts_editorial_ready_status(status, temp_topics_file):
    register_topic("demo", title="Demo", status=status)

    assert validate_topic_lifecycle("demo", mock=False) == status


@pytest.mark.parametrize("status", ["draft", "suggested", "processing", "done", "error"])
def test_real_initial_run_rejects_non_initial_status(status, temp_topics_file):
    register_topic("demo", title="Demo", status=status)

    with pytest.raises(ValidationError, match="cannot start REAL initial run"):
        validate_topic_lifecycle("demo", mock=False)


@pytest.mark.parametrize("status", ["approved", "ready", "done", "error"])
def test_real_resume_accepts_recoverable_status(status, temp_topics_file):
    register_topic("demo", title="Demo", status=status)

    assert (
        validate_topic_lifecycle("demo", mock=False, resume_from="fact_check")
        == status
    )


@pytest.mark.parametrize("status", ["draft", "suggested", "processing"])
def test_real_resume_rejects_non_recoverable_status(status, temp_topics_file):
    register_topic("demo", title="Demo", status=status)

    with pytest.raises(ValidationError, match="cannot start REAL resume/update"):
        validate_topic_lifecycle("demo", mock=False, resume_from="fact_check")


def test_mock_and_dry_run_do_not_require_registry_entry(temp_topics_file):
    assert validate_topic_lifecycle("missing", mock=True) is None
    assert validate_topic_lifecycle("missing", mock=False, dry_run=True) is None


def test_pipeline_result_persists_starting_topic_status(tmp_path):
    result = PipelineResult(
        topic="demo",
        mode="REAL",
        topic_status_at_start="approved",
    )

    result.save(tmp_path)

    assert result.to_dict()["topic_status_at_start"] == "approved"


def test_pipeline_rejects_real_draft_before_status_write(
    monkeypatch,
    temp_topics_file,
):
    register_topic("demo", title="Demo", status="draft")
    status_updates = []
    config = GenerationConfig.from_dict(
        {
            "script": {
                "generation": {
                    "provider": "local_http",
                    "endpoint": "http://127.0.0.1:11434/api/generate",
                    "model": "contract-model",
                }
            }
        }
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "load_generation_config", lambda topic_dir: config)
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )

    with pytest.raises(ValidationError, match="cannot start REAL initial run"):
        pipeline.run("demo", mock=False, product="text")

    assert status_updates == []


def test_real_update_rejects_status_before_cleaning(monkeypatch, temp_topics_file):
    register_topic("demo", title="Demo", status="draft")
    monkeypatch.setattr(
        update_pipeline,
        "clean_step_output",
        lambda *args: pytest.fail("rejected update must not clean artifacts"),
    )

    with pytest.raises(ValidationError, match="cannot start REAL resume/update"):
        update_pipeline.update_topic("demo", "fact_check", mock=False)


def test_set_status_command_updates_registry(temp_topics_file):
    register_topic("demo", title="Demo", status="draft")

    exit_code = topic_commands.handle_set_status(
        SimpleNamespace(topic="demo", status="approved")
    )

    assert exit_code == 0
    assert get_topic("demo").status == "approved"


def test_queue_failure_keeps_topic_pending(monkeypatch):
    acknowledgements = []
    monkeypatch.setattr(queue_commands, "peek_next", lambda: "demo")
    monkeypatch.setattr(
        queue_commands,
        "pop_next",
        lambda expected_topic=None: acknowledgements.append(expected_topic),
    )
    monkeypatch.setattr(
        queue_commands,
        "run",
        lambda **kwargs: SimpleNamespace(is_success=lambda: False, steps=[object()]),
    )

    exit_code = queue_commands.handle_queue(
        SimpleNamespace(queue_cmd="run", mock=True, product="text")
    )

    assert exit_code == 2
    assert acknowledgements == []


def test_queue_topic_lock_result_keeps_topic_pending(monkeypatch):
    acknowledgements = []
    monkeypatch.setattr(queue_commands, "peek_next", lambda: "demo")
    monkeypatch.setattr(
        queue_commands,
        "pop_next",
        lambda expected_topic=None: acknowledgements.append(expected_topic),
    )
    monkeypatch.setattr(
        queue_commands,
        "run",
        lambda **kwargs: SimpleNamespace(is_success=lambda: True, steps=[]),
    )

    exit_code = queue_commands.handle_queue(
        SimpleNamespace(queue_cmd="run", mock=True, product="text")
    )

    assert exit_code == 2
    assert acknowledgements == []


def test_queue_acknowledgement_rejects_changed_head(tmp_path, monkeypatch):
    queue_path = tmp_path / "queue.yaml"
    monkeypatch.setattr(queue_service, "QUEUE_FILE", queue_path)
    queue_service.save_queue(["other"])

    with pytest.raises(ValidationError, match="Queue head changed"):
        queue_service.pop_next(expected_topic="demo")

    assert queue_service.load_queue() == ["other"]
