"""Isolate project paths and supply shared fixtures for the test suite."""

import pytest

@pytest.fixture
def temp_topics_file(tmp_path, monkeypatch):
    topics = tmp_path / "topics.yaml"
    topics.write_text("", encoding="utf-8")

    monkeypatch.setattr(
        "core.infrastructure.storage.topic_registry.TOPICS_FILE",
        topics)

    return topics

@pytest.fixture
def temp_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr("core.application.topic.topic_initializer.DATA_DIR", tmp_path)

    return tmp_path

@pytest.fixture
def isolated_env(temp_topics_file, temp_data_dir):
    """
    Fully isolated test environment:
    - empty topics.yaml
    - isolated data/
    """
    return {
        "topics_file": temp_topics_file,
        "data_dir": temp_data_dir,}
