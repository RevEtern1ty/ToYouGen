import yaml
import os

TOPICS_FILE = "topics.yaml"

def load_topics() -> dict:
    if not os.path.exists(TOPICS_FILE):
        return {}
    with open(TOPICS_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}

def get_topic(topic_id: str) -> dict:
    topics = load_topics()
    if topic_id not in topics:
        raise ValueError(f"Unknown topic: {topic_id}")
    return topics[topic_id]

def is_topic_ready(topic_id: str) -> bool:
    topic = get_topic(topic_id)
    return topic.get("status") in {"approved", "ready"}