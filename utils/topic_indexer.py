import yaml

from pathlib import Path
from exceptions.validation import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TOPICS_FILE = PROJECT_ROOT / "topics.yaml"

ALLOWED_STATUSES = {
    "draft",
    "suggested",
    "approved",
    "ready",
    "processing",
    "done",
    "error",
}

def load_topics() -> dict:
    """
    Load all topics from topics.yaml.
    """
    if not TOPICS_FILE.exists():
        return {}

    with open(TOPICS_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def get_topic(topic_id: str) -> dict:
    """
    Get single topic definition by id.
    """
    topics = load_topics()

    if topic_id not in topics:
        raise ValidationError(f"Unknown topic: {topic_id}")

    topic = topics[topic_id]

    if "status" not in topic:
        raise ValidationError(f"Topic '{topic_id}' has no status")

    if topic["status"] not in ALLOWED_STATUSES:
        raise ValidationError(
            f"Invalid status '{topic['status']}' for topic '{topic_id}'"
        )

    return topic

def is_topic_ready(topic_id: str) -> bool:
    """
    Topic is ready to run pipeline.
    """
    topic = get_topic(topic_id)
    return topic["status"] in {"approved", "ready"}