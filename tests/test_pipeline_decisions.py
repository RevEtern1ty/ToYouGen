"""Check when the pipeline runs, skips or blocks a step."""

from core.infrastructure.storage.topic_registry import register_topic, is_runnable

def test_pipeline_allowed_only_for_approved(temp_topics_file):
    register_topic("draft_topic", title="D", status="draft")
    register_topic("approved_topic", title="A", status="approved")

    assert not is_runnable("draft_topic")
    assert is_runnable("approved_topic")