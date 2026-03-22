from cli.init_topic import init_topic
from core.infrastructure.storage.topic_registry import list_topics

def test_init_topic_creates_files(isolated_env):

    topic_dir = init_topic(
        "moon_landing",
        title="Moon Landing",
        status="approved",)

    assert (topic_dir / "topic.yaml").exists()
    assert (topic_dir / "config.yaml").exists()
    assert (topic_dir / "context.txt").exists()

    topics = list_topics()
    assert "moon_landing" in topics
    assert topics["moon_landing"].status == "approved"


def test_init_topic_overwrite(isolated_env):
    init_topic("x", title="X", status="draft")
    init_topic("x", title="X2", status="approved", overwrite=True)

    topics = list_topics()
    assert topics["x"].title == "X2"
    assert topics["x"].status == "approved"

