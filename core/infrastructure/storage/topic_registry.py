"""Read, update and validate the topic registry shared by all clients."""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

import yaml

from core.application.topic.validation import validate_topic_id
from core.domain.statuses import ALLOWED_STATUSES
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import TOPICS_FILE
from exceptions.validation import ValidationError


TOPIC_ENTRY_FIELDS = {
    "title",
    "status",
    "niche",
    "cluster",
    "episode",
    "created_at",
}


@dataclass(frozen=True)
class TopicEntry:
    title: str
    status: str
    niche: Optional[str] = None
    cluster: Optional[str] = None
    episode: Optional[int] = None
    created_at: Optional[str] = None


def load_registry(topics_file: Path | None = None) -> Dict[str, dict]:
    path = Path(topics_file) if topics_file is not None else TOPICS_FILE
    if not path.exists():
        return {}

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValidationError(f"Invalid topic registry: {exc}") from exc

    return validate_registry_data(data or {})


def save_registry(
    topics: Dict[str, dict],
    topics_file: Path | None = None,
) -> None:
    path = Path(topics_file) if topics_file is not None else TOPICS_FILE
    topics = validate_registry_data(topics)
    atomic_write_text(
        path,
        yaml.safe_dump(topics, sort_keys=True, allow_unicode=True),
    )


def validate_registry_data(data: object) -> Dict[str, dict]:
    if not isinstance(data, dict):
        raise ValidationError("Invalid topic registry: root must be a mapping")

    validated: Dict[str, dict] = {}
    for raw_topic_id, raw_entry in data.items():
        if not isinstance(raw_topic_id, str):
            raise ValidationError("Invalid topic registry: topic ids must be strings")
        topic_id = validate_topic_id(raw_topic_id)
        if not isinstance(raw_entry, dict):
            raise ValidationError(
                f"Invalid topic registry entry '{topic_id}': expected mapping"
            )

        unknown = set(raw_entry) - TOPIC_ENTRY_FIELDS
        if unknown:
            raise ValidationError(
                f"Invalid topic registry entry '{topic_id}': "
                f"unknown fields {sorted(unknown)}"
            )

        title = str(raw_entry.get("title") or "").strip()
        status = str(raw_entry.get("status") or "").strip()
        if not title:
            raise ValidationError(
                f"Invalid topic registry entry '{topic_id}': title is required"
            )
        if status not in ALLOWED_STATUSES:
            raise ValidationError(
                f"Invalid topic registry entry '{topic_id}': "
                f"status must be one of {sorted(ALLOWED_STATUSES)}"
            )

        entry = {"title": title, "status": status}
        for field in ("niche", "cluster"):
            value = raw_entry.get(field)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValidationError(
                        f"Invalid topic registry entry '{topic_id}': "
                        f"{field} must be a non-empty string"
                    )
                entry[field] = value.strip()

        episode = raw_entry.get("episode")
        if episode is not None:
            if isinstance(episode, bool) or not isinstance(episode, int) or episode < 0:
                raise ValidationError(
                    f"Invalid topic registry entry '{topic_id}': "
                    "episode must be a non-negative integer"
                )
            entry["episode"] = episode

        created_at = raw_entry.get("created_at")
        if created_at is not None:
            if isinstance(created_at, datetime):
                created_at = created_at.isoformat()
            if not isinstance(created_at, str) or not created_at.strip():
                raise ValidationError(
                    f"Invalid topic registry entry '{topic_id}': "
                    "created_at must be a string"
                )
            entry["created_at"] = created_at.strip()

        validated[topic_id] = entry

    return validated


def validate_topic_registration(
    topic_id: str,
    *,
    status: str,
    overwrite: bool,
    topics_file: Path | None = None,
) -> None:
    topic_id = validate_topic_id(topic_id)
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"Invalid status '{status}'. Allowed: {sorted(ALLOWED_STATUSES)}"
        )
    if topic_id in load_registry(topics_file) and not overwrite:
        raise ValidationError(
            f"Topic already exists in registry: {topic_id} (use --overwrite)"
        )


def list_topics(
    topics_file: Path | None = None,
) -> Dict[str, TopicEntry]:
    return {
        topic_id: TopicEntry(**data)
        for topic_id, data in load_registry(topics_file).items()
    }


def get_topic(
    topic_id: str,
    topics_file: Path | None = None,
) -> TopicEntry:
    topic_id = validate_topic_id(topic_id)
    topics = list_topics(topics_file)
    if topic_id not in topics:
        raise ValidationError(f"Unknown topic: {topic_id}")
    return topics[topic_id]


def register_topic(
    topic_id: str,
    *,
    title: str,
    status: str,
    niche: Optional[str] = None,
    cluster: Optional[str] = None,
    episode: Optional[int] = None,
    overwrite: bool = False,
    topics_file: Path | None = None,
) -> None:
    topic_id = validate_topic_id(topic_id)
    validate_topic_registration(
        topic_id,
        status=status,
        overwrite=overwrite,
        topics_file=topics_file,
    )
    topics = load_registry(topics_file)
    entry = {
        "title": title,
        "status": status,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    if niche:
        entry["niche"] = niche
    if cluster:
        entry["cluster"] = cluster
    if episode is not None:
        entry["episode"] = episode
    topics[topic_id] = entry
    save_registry(topics, topics_file)


def update_status(
    topic_id: str,
    status: str,
    topics_file: Path | None = None,
) -> None:
    topic_id = validate_topic_id(topic_id)
    if status not in ALLOWED_STATUSES:
        raise ValidationError(
            f"Invalid status '{status}'. Allowed: {sorted(ALLOWED_STATUSES)}"
        )
    topics = load_registry(topics_file)
    if topic_id not in topics:
        raise ValidationError(f"Unknown topic: {topic_id}")
    topics[topic_id]["status"] = status
    save_registry(topics, topics_file)


def remove_topic(
    topic: str,
    topics_file: Path | None = None,
) -> bool:
    topic = validate_topic_id(topic)
    data = load_registry(topics_file)
    if topic not in data:
        return False
    del data[topic]
    save_registry(data, topics_file)
    return True


def is_runnable(
    topic_id: str,
    topics_file: Path | None = None,
) -> bool:
    return get_topic(topic_id, topics_file).status in {"approved", "ready"}
