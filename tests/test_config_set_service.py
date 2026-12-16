"""Verify configuration writes and rollback of invalid values."""

import pytest

from core.service import config_service
from exceptions.validation import ValidationError


def write_topic(topic_dir, config_text=""):
    topic_dir.mkdir(parents=True)
    (topic_dir / "topic.yaml").write_text("title: Demo\nstatus: approved\n", encoding="utf-8")
    (topic_dir / "context.txt").write_text("Demo context.\n", encoding="utf-8")
    (topic_dir / "config.yaml").write_text(config_text, encoding="utf-8")


def test_set_topic_config_value_writes_known_leaf_key(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    topic_dir = data_root / "demo"
    write_topic(topic_dir, "pipeline:\n  fail_fast: true\n")
    monkeypatch.setattr(config_service, "DATA_DIR", data_root)

    report = config_service.set_topic_config_value(
        "demo",
        "pipeline.fail_fast",
        "false",
    )

    assert report["value"] is False
    assert report["config"]["pipeline"]["fail_fast"] is False
    assert "fail_fast: false" in (topic_dir / "config.yaml").read_text(encoding="utf-8")


def test_set_topic_config_value_rolls_back_invalid_value(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    topic_dir = data_root / "demo"
    original = "pipeline:\n  fail_fast: true\n"
    write_topic(topic_dir, original)
    monkeypatch.setattr(config_service, "DATA_DIR", data_root)

    with pytest.raises(ValidationError):
        config_service.set_topic_config_value(
            "demo",
            "pipeline.fail_fast",
            "not_a_boolean",
        )

    assert (topic_dir / "config.yaml").read_text(encoding="utf-8") == original


def test_set_topic_config_value_rejects_unknown_key(tmp_path, monkeypatch):
    data_root = tmp_path / "data"
    write_topic(data_root / "demo", "")
    monkeypatch.setattr(config_service, "DATA_DIR", data_root)

    with pytest.raises(ValidationError):
        config_service.set_topic_config_value("demo", "unknown.value", "1")
