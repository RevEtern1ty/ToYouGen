"""Check topic registration and persistence of lifecycle changes."""

import pytest
from exceptions.validation import ValidationError
from core.infrastructure.storage.topic_registry import (register_topic, list_topics,
                                                        update_status, is_runnable, )

def test_register_and_list_topic(temp_topics_file):
    register_topic(
        "napoleon",
        title="Napoleon Bonaparte",
        status="draft",
        niche="history",)

    topics = list_topics()

    assert "napoleon" in topics
    assert topics["napoleon"].status == "draft"
    assert topics["napoleon"].title == "Napoleon Bonaparte"


def test_update_topic_status(temp_topics_file):
    register_topic(
        "chernobyl",
        title="Chernobyl Disaster",
        status="draft",)

    update_status("chernobyl", "approved")

    topics = list_topics()
    assert topics["chernobyl"].status == "approved"


def test_is_runnable_logic(temp_topics_file):
    register_topic("a", title="A", status="draft")
    register_topic("b", title="B", status="approved")

    assert is_runnable("a") is False
    assert is_runnable("b") is True

def test_invalid_status_rejected(temp_topics_file):
    with pytest.raises(ValidationError):
        register_topic("x", title="X", status="nonsense")