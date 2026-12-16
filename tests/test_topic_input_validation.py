"""Reject malformed topic inputs and unsafe identifiers."""

from pathlib import Path

import pytest

import core.application.config.generation_config_loader as config_loader
import core.pipeline.pipeline as pipeline
import core.production.content.validate_topic as validate_topic
from core.application.topic.validation import validate_topic_id
from exceptions.validation import ValidationError


@pytest.mark.parametrize(
    "topic",
    ["../outside", "..\\outside", "/absolute", "nested/topic", "C:\\temp", ""],
)
def test_pipeline_rejects_unsafe_topic_before_path_access(topic, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "build_pipeline_steps",
        lambda product: pytest.fail("steps must not be built for an unsafe topic"),
    )
    monkeypatch.setattr(
        pipeline,
        "load_generation_config",
        lambda topic_dir: pytest.fail("config must not be read for an unsafe topic"),
    )

    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        pipeline.run(topic, mock=True)


def test_topic_id_validator_accepts_safe_ids():
    assert validate_topic_id("history_01") == "history_01"
    assert validate_topic_id("history-01") == "history-01"


def test_validate_topic_accepts_complete_input(tmp_path, monkeypatch):
    _write_topic(tmp_path, "demo")
    monkeypatch.setattr(validate_topic, "DATA_DIR", tmp_path)

    result = validate_topic.run("demo", mock=True)

    assert result["topic"] == "demo"
    assert len(result["validated_files"]) == 3


def test_validate_topic_rejects_directory_in_place_of_file(tmp_path, monkeypatch):
    topic_dir = _write_topic(tmp_path, "demo")
    (topic_dir / "config.yaml").unlink()
    (topic_dir / "config.yaml").mkdir()
    monkeypatch.setattr(validate_topic, "DATA_DIR", tmp_path)

    with pytest.raises(ValidationError, match="Required path is not a file"):
        validate_topic.run("demo")


def test_validate_topic_rejects_empty_context(tmp_path, monkeypatch):
    topic_dir = _write_topic(tmp_path, "demo")
    (topic_dir / "context.txt").write_text("   \n", encoding="utf-8")
    monkeypatch.setattr(validate_topic, "DATA_DIR", tmp_path)

    with pytest.raises(ValidationError, match="non-empty source context"):
        validate_topic.run("demo")


def test_validate_topic_wraps_invalid_context_encoding(tmp_path, monkeypatch):
    topic_dir = _write_topic(tmp_path, "demo")
    (topic_dir / "context.txt").write_bytes(b"\xff\xfe")
    monkeypatch.setattr(validate_topic, "DATA_DIR", tmp_path)

    with pytest.raises(ValidationError, match="Invalid context.txt"):
        validate_topic.run("demo")


@pytest.mark.parametrize(
    ("topic_yaml", "message"),
    [
        ("title: Demo\nstatus: unknown\n", "status must be one of"),
        ("id: other\ntitle: Demo\nstatus: approved\n", "does not match"),
        ("status: approved\n", "non-empty title"),
        ("title: [\n", "Invalid topic metadata"),
    ],
)
def test_validate_topic_rejects_invalid_metadata(
    tmp_path,
    monkeypatch,
    topic_yaml,
    message,
):
    topic_dir = _write_topic(tmp_path, "demo")
    (topic_dir / "topic.yaml").write_text(topic_yaml, encoding="utf-8")
    monkeypatch.setattr(validate_topic, "DATA_DIR", tmp_path)

    with pytest.raises(ValidationError, match=message):
        validate_topic.run("demo")


def test_generation_config_loader_wraps_invalid_yaml(tmp_path):
    topic_dir = tmp_path / "demo"
    topic_dir.mkdir()
    (topic_dir / "config.yaml").write_text("script: [\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="Invalid generation config for demo"):
        config_loader.load_generation_config(topic_dir)


def test_pipeline_rejects_invalid_config_before_status_write(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    topic_dir = _write_topic(data_root, "demo")
    (topic_dir / "config.yaml").write_text(
        "unknown_section:\n  enabled: true\n",
        encoding="utf-8",
    )
    status_updates = []
    monkeypatch.setattr(pipeline, "DATA_DIR", data_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(pipeline, "is_topic_locked", lambda topic: False)
    monkeypatch.setattr(
        pipeline,
        "update_status",
        lambda topic, status: status_updates.append((topic, status)),
    )

    with pytest.raises(ValidationError, match="unknown_section"):
        pipeline.run("demo", mock=True)

    assert status_updates == []


def _write_topic(data_root: Path, topic: str) -> Path:
    topic_dir = data_root / topic
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text(
        f"id: {topic}\ntitle: Demo Topic\nstatus: approved\n",
        encoding="utf-8",
    )
    (topic_dir / "context.txt").write_text(
        "A documented source sentence.",
        encoding="utf-8",
    )
    (topic_dir / "config.yaml").write_text(
        "script:\n  generation:\n    provider: mock\n",
        encoding="utf-8",
    )
    return topic_dir
