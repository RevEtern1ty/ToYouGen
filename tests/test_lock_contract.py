"""Verify topic locks, artifact locks and invalid lock paths."""

import json

import pytest

from core.application.pipeline_operation import clean_pipeline
from core.application.topic import lock_topic
from core.infrastructure.storage import lock_store
from core.pipeline.artifacts.artifacts import ALL_ARTIFACT_KEYS
from exceptions.validation import ValidationError
from ui.core import command_builder


def test_logical_artifact_key_locks_physical_clean_target(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = topic_dir / "script.txt"
    script.write_text("protected", encoding="utf-8")
    _patch_output_root(output_root, monkeypatch)

    lock_topic.lock_topic_artifact("demo", "script_path")
    clean_pipeline.clean_step_output("demo", "assemble_script")

    assert script.read_text(encoding="utf-8") == "protected"
    assert lock_store.load_locks("demo")["artifacts"] == ["script.txt"]


def test_logical_artifact_unlock_allows_clean(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = topic_dir / "script.txt"
    script.write_text("remove", encoding="utf-8")
    _patch_output_root(output_root, monkeypatch)

    lock_topic.lock_topic_artifact("demo", "script_path")
    lock_topic.unlock_topic_artifact("demo", "script_path")
    clean_pipeline.clean_step_output("demo", "assemble_script")

    assert not script.exists()


@pytest.mark.parametrize(
    "document",
    [
        "not-json",
        json.dumps([]),
        json.dumps({"topic": "yes", "steps": [], "artifacts": []}),
        json.dumps({"topic": False, "steps": "fact_check", "artifacts": []}),
        json.dumps({"topic": False, "steps": [], "artifacts": ["../outside"]}),
    ],
)
def test_invalid_lock_document_fails_closed(tmp_path, monkeypatch, document):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    script = topic_dir / "script.txt"
    script.write_text("keep", encoding="utf-8")
    (topic_dir / lock_store.LOCKS_FILE_NAME).write_text(document, encoding="utf-8")
    _patch_output_root(output_root, monkeypatch)

    with pytest.raises(ValidationError):
        clean_pipeline.clean_topic_output("demo")

    assert script.read_text(encoding="utf-8") == "keep"


def test_unknown_step_lock_is_rejected_before_write(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    _patch_output_root(output_root, monkeypatch)

    with pytest.raises(ValidationError, match="Unknown lock step"):
        lock_topic.lock_topic_step("demo", "unknown_step")

    assert not (output_root / "demo" / lock_store.LOCKS_FILE_NAME).exists()


def test_desktop_artifact_choices_come_from_registry():
    assert command_builder.ARTIFACTS == tuple(ALL_ARTIFACT_KEYS)
    assert command_builder.lock_artifact("demo", "script_path").args[-1] == "script_path"

    with pytest.raises(ValueError, match="Artifact must be one of"):
        command_builder.lock_artifact("demo", "script.txt")


def _patch_output_root(output_root, monkeypatch):
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(clean_pipeline, "OUTPUT_DIR", output_root)
