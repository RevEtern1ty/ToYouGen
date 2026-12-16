"""Verify aggregate pipeline results for success and failure paths."""

import pytest

import core.pipeline.pipeline as pipeline
from core.domain.config.generation_config import GenerationConfig
from core.infrastructure.storage import lock_store
from exceptions.validation import ValidationError


def test_topic_lock_has_explicit_unsuccessful_outcome(tmp_path, monkeypatch):
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", tmp_path)
    lock_store.lock_topic("demo")

    result = pipeline.run("demo", mock=True)

    assert result.outcome == "topic_locked"
    assert not result.is_success()
    lock_store.unlock_topic("demo")
    assert not pipeline.is_topic_locked("demo")


def test_dry_run_has_explicit_successful_outcome_without_status_write(monkeypatch):
    status_updates = []
    _patch_pre_execution_pipeline(monkeypatch, status_updates)

    result = pipeline.run("demo", mock=True, dry_run=True)

    assert result.outcome == "dry_run"
    assert result.is_success()
    assert status_updates == []


def test_nothing_to_resume_does_not_write_processing_status(monkeypatch):
    status_updates = []
    _patch_pre_execution_pipeline(monkeypatch, status_updates)
    monkeypatch.setattr(pipeline, "resolve_auto_resume_step", lambda *args, **kwargs: None)

    result = pipeline.run("demo", mock=True, resume_from="auto")

    assert result.outcome == "nothing_to_resume"
    assert result.is_success()
    assert status_updates == []


def test_unknown_resume_step_does_not_write_processing_status(monkeypatch):
    status_updates = []
    _patch_pre_execution_pipeline(monkeypatch, status_updates)

    with pytest.raises(ValidationError, match="Unknown resume step"):
        pipeline.run("demo", mock=True, resume_from="unknown")

    assert status_updates == []


def _patch_pre_execution_pipeline(monkeypatch, status_updates):
    config = GenerationConfig.from_dict(
        {"script": {"generation": {"provider": "mock"}}}
    )
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(pipeline, "load_generation_config", lambda topic_dir: config)
    monkeypatch.setattr(pipeline, "discover_artifacts", lambda topic_dir: {})
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )
