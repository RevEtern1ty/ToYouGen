from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime,timezone
from core.domain.statuses import ALLOWED_STATUSES

import yaml

from exceptions.validation import ValidationError


# Path to global topics registry
TOPICS_FILE = Path("topics.yaml")

@dataclass(frozen=True)
class TopicEntry:
    """
    Immutable representation of a topic registry entry.
    """
    title: str
    status: str
    niche: Optional[str] = None
    cluster: Optional[str] = None
    episode: Optional[int] = None
    created_at: Optional[str] = None


def load_registry() -> Dict[str, dict]:
    if not TOPICS_FILE.exists():
        return {}

    data = yaml.safe_load(TOPICS_FILE.read_text(encoding="utf-8"))
    return data or {}


def save_registry(topics: Dict[str, dict]) -> None:
    TOPICS_FILE.write_text(
        yaml.safe_dump(topics, sort_keys=True, allow_unicode=True),
        encoding="utf-8",)


def list_topics() -> Dict[str, TopicEntry]:
    """
    Return all topics from registry.
    """
    raw = load_registry()
    return {
        topic_id: TopicEntry(**data)
        for topic_id, data in raw.items()}


def get_topic(topic_id: str) -> TopicEntry:
    """
    Get single topic by id.
    """
    topics = list_topics()

    if topic_id not in topics:
        raise ValidationError(f"Unknown topic: {topic_id}")

    return topics[topic_id]


def register_topic(topic_id: str,*,title: str,status: str,
        niche: Optional[str] = None,cluster: Optional[str] = None,
                   episode: Optional[int] = None,overwrite: bool = False,) -> None:
    """
    Register or update topic in registry.
    """
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"Invalid status '{status}'. Allowed: {sorted(ALLOWED_STATUSES)}")

    topics = load_registry()

    if topic_id in topics and not overwrite:
        raise ValidationError(
            f"Topic already exists in registry: {topic_id} (use --overwrite)")

    entry = {
        "title": title,
        "status": status,
        "created_at": datetime.now(timezone.utc).isoformat(),}
    if niche:
        entry["niche"] = niche

    if cluster:
        entry["cluster"] = cluster

    if episode is not None:
        entry["episode"] = episode



    topics[topic_id] = entry
    save_registry(topics)


def update_status(topic_id: str, status: str) -> None:
    """
    Update topic status only.
    """
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"Invalid status '{status}'. Allowed: {sorted(ALLOWED_STATUSES)}")

    topics = load_registry()

    if topic_id not in topics:
        raise ValidationError(f"Unknown topic: {topic_id}")

    topics[topic_id]["status"] = status
    save_registry(topics)

def remove_topic(topic: str) -> bool:
    data = load_registry()

    if topic not in data:
        return False

    del data[topic]
    save_registry(data)

    return True


def is_runnable(topic_id: str) -> bool:
    """
    Topic can be processed by pipeline.
    """
    topic = get_topic(topic_id)
    return topic.status in {"approved", "ready"}