"""Reject unsafe filesystem targets during maintenance commands."""

import pytest

from cli.commands import delete_commands
from core.application.pipeline_operation import clean_pipeline
from core.infrastructure.storage import lock_store
from exceptions.validation import ValidationError


@pytest.mark.parametrize("topic", ["../victim", "..\\victim", "/absolute", "C:\\temp"])
def test_clean_all_rejects_unsafe_topic_before_deletion(tmp_path, monkeypatch, topic):
    output_root = tmp_path / "output"
    victim = tmp_path / "victim"
    victim.mkdir()
    marker = victim / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(clean_pipeline, "OUTPUT_DIR", output_root)

    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        clean_pipeline.clean_topic_output(topic, force=True)

    assert marker.read_text(encoding="utf-8") == "keep"


def test_clean_step_rejects_unsafe_topic_before_lock_read(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(clean_pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(
        clean_pipeline,
        "is_step_locked",
        lambda *args: pytest.fail("unsafe topic must be rejected before lock access"),
    )

    with pytest.raises(ValidationError, match="Invalid topic name"):
        clean_pipeline.clean_step_output("../victim", "fact_check")


def test_clean_remove_path_rejects_target_outside_topic(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    topic_dir.mkdir(parents=True)
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(clean_pipeline, "OUTPUT_DIR", output_root)

    with pytest.raises(ValidationError, match="outside allowed root"):
        clean_pipeline.remove_path("demo", outside)

    assert outside.read_text(encoding="utf-8") == "keep"


def test_clean_valid_topic_removes_only_its_output(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    topic_dir = output_root / "demo"
    other_dir = output_root / "other"
    topic_dir.mkdir(parents=True)
    other_dir.mkdir()
    (topic_dir / "script.txt").write_text("remove", encoding="utf-8")
    marker = other_dir / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(clean_pipeline, "OUTPUT_DIR", output_root)
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)

    clean_pipeline.clean_topic_output("demo", force=True)

    assert not topic_dir.exists()
    assert marker.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("topic", ["../victim", "..\\victim", "/absolute", "C:\\temp"])
def test_lock_store_rejects_unsafe_topic_before_write(tmp_path, monkeypatch, topic):
    output_root = tmp_path / "output"
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)

    with pytest.raises(ValidationError, match="Topic name|Invalid topic name"):
        lock_store.save_locks(topic, {"topic": False, "steps": [], "artifacts": []})

    assert not output_root.exists()


@pytest.mark.parametrize("artifact", ["../outside.txt", "..\\outside.txt"])
def test_lock_store_rejects_artifact_traversal(tmp_path, monkeypatch, artifact):
    output_root = tmp_path / "output"
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)

    with pytest.raises(ValidationError, match="must not contain"):
        lock_store.lock_artifact("demo", artifact)

    assert not (output_root / "demo" / lock_store.LOCKS_FILE_NAME).exists()


def test_lock_store_writes_valid_lock_inside_topic(tmp_path, monkeypatch):
    output_root = tmp_path / "output"
    monkeypatch.setattr(lock_store, "OUTPUT_DIR", output_root)

    lock_store.lock_step("demo", "fact_check")

    assert lock_store.load_locks("demo")["steps"] == ["fact_check"]
    assert (output_root / "demo" / lock_store.LOCKS_FILE_NAME).is_file()


def test_legacy_delete_form_is_disabled(capsys):
    assert delete_commands.handle_delete(["demo"]) == 2

    output = capsys.readouterr().out
    assert "Legacy delete <topic> is disabled" in output
    assert "delete topic demo --yes" in output
