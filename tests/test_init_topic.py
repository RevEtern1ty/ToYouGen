"""Exercise topic initialization and rollback on partial failure."""

import yaml
import pytest

from core.application.config.generation_config_loader import load_generation_config
from core.application.topic import topic_initializer
from core.application.topic.topic_initializer import init_topic
from core.infrastructure.storage.topic_registry import list_topics, register_topic
from exceptions.validation import ValidationError

def test_init_topic_creates_files(isolated_env):

    topic_dir = init_topic(
        "moon_landing",
        title="Moon Landing",
        status="approved",)

    assert (topic_dir / "topic.yaml").exists()
    assert (topic_dir / "config.yaml").exists()
    assert (topic_dir / "context.txt").exists()

    raw_config = yaml.safe_load((topic_dir / "config.yaml").read_text(encoding="utf-8"))
    assert "generation" not in raw_config
    assert "output" not in raw_config
    assert "content" not in raw_config
    assert raw_config["script"]["scene_mode"] == "auto"
    assert raw_config["script"]["generation"]["provider"] == "mock"
    assert raw_config["images"]["images_per_scene"] == 2
    assert raw_config["pipeline"]["retry_count"] == 3

    config = load_generation_config(topic_dir)
    assert config.script.scene_mode == "auto"
    assert config.script.generation.provider == "mock"
    assert config.images.images_per_scene == 2
    assert config.pipeline.retry_count == 3

    topics = list_topics()
    assert "moon_landing" in topics
    assert topics["moon_landing"].status == "approved"


def test_init_topic_persists_generation_profile(isolated_env):
    topic_dir = init_topic(
        "profile_demo",
        title="Profile Demo",
        language="Russian",
        style="Umbra Scientia",
        tone="measured and mysterious",
        target_duration_sec=480,
    )

    raw_config = yaml.safe_load(
        (topic_dir / "config.yaml").read_text(encoding="utf-8")
    )
    assert raw_config["script"]["language"] == "Russian"
    assert raw_config["script"]["style"] == "Umbra Scientia"
    assert raw_config["script"]["tone"] == "measured and mysterious"
    assert raw_config["script"]["target_duration_sec"] == 480

    config = load_generation_config(topic_dir)
    assert config.script.language == "Russian"
    assert config.script.style == "Umbra Scientia"
    assert config.script.tone == "measured and mysterious"
    assert config.script.target_duration_sec == 480


def test_init_topic_overwrite(isolated_env):
    init_topic("x", title="X", status="draft")
    init_topic("x", title="X2", status="approved", overwrite=True)

    topics = list_topics()
    assert topics["x"].title == "X2"
    assert topics["x"].status == "approved"


def test_registry_conflict_is_rejected_before_data_write(isolated_env):
    register_topic("registry_only", title="Registry Only", status="draft")

    with pytest.raises(ValidationError, match="already exists in registry"):
        init_topic("registry_only")

    assert not (isolated_env["data_dir"] / "registry_only").exists()


def test_invalid_status_is_rejected_before_data_write(isolated_env):
    with pytest.raises(ValidationError, match="Invalid status"):
        init_topic("invalid_status", status="unknown")

    assert not (isolated_env["data_dir"] / "invalid_status").exists()


def test_existing_file_is_not_treated_as_topic_directory(isolated_env):
    topic_path = isolated_env["data_dir"] / "not_a_directory"
    topic_path.write_text("keep", encoding="utf-8")

    with pytest.raises(ValidationError, match="not a directory"):
        init_topic("not_a_directory", overwrite=True)

    assert topic_path.read_text(encoding="utf-8") == "keep"


def test_new_topic_rolls_back_when_registry_write_fails(isolated_env, monkeypatch):
    monkeypatch.setattr(
        topic_initializer,
        "register_topic",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("registry failed")),
    )

    with pytest.raises(OSError, match="registry failed"):
        init_topic("rollback_new")

    assert not (isolated_env["data_dir"] / "rollback_new").exists()
    assert not list(isolated_env["data_dir"].glob(".rollback_new.*"))


def test_overwrite_restores_original_when_registry_write_fails(
    isolated_env,
    monkeypatch,
):
    topic_dir = init_topic("restore_me", title="Original", status="draft")
    marker = topic_dir / "source-note.txt"
    marker.write_text("keep", encoding="utf-8")
    original_metadata = (topic_dir / "topic.yaml").read_text(encoding="utf-8")
    monkeypatch.setattr(
        topic_initializer,
        "register_topic",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("registry failed")),
    )

    with pytest.raises(OSError, match="registry failed"):
        init_topic("restore_me", title="Replacement", status="approved", overwrite=True)

    assert (topic_dir / "topic.yaml").read_text(encoding="utf-8") == original_metadata
    assert marker.read_text(encoding="utf-8") == "keep"
    assert list_topics()["restore_me"].title == "Original"


def test_overwrite_write_failure_leaves_original_untouched(isolated_env, monkeypatch):
    topic_dir = init_topic("write_failure", title="Original", status="draft")
    original_metadata = (topic_dir / "topic.yaml").read_text(encoding="utf-8")

    def fail_write(staging_dir, **kwargs):
        (staging_dir / "partial.txt").write_text("partial", encoding="utf-8")
        raise OSError("file write failed")

    monkeypatch.setattr(topic_initializer, "_write_topic_files", fail_write)

    with pytest.raises(OSError, match="file write failed"):
        init_topic("write_failure", title="Replacement", overwrite=True)

    assert (topic_dir / "topic.yaml").read_text(encoding="utf-8") == original_metadata
    assert not (topic_dir / "partial.txt").exists()
    assert not list(isolated_env["data_dir"].glob(".write_failure.*"))


def test_topic_title_is_serialized_as_yaml_data(isolated_env):
    title = "Demo\nstatus: done"
    topic_dir = init_topic("safe_title", title=title, status="approved")

    metadata = yaml.safe_load((topic_dir / "topic.yaml").read_text(encoding="utf-8"))

    assert metadata["title"] == title
    assert metadata["status"] == "approved"

