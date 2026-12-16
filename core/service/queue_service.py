"""Select registered topics for ordered batch execution."""

import yaml

from core.application.topic.validation import validate_topic_id
from core.infrastructure.logging.logger import log
from core.infrastructure.storage.atomic import atomic_write_text
from core.infrastructure.storage.paths import DATA_DIR
from core.infrastructure.storage.topic_registry import get_topic
from exceptions.validation import ValidationError


QUEUE_FILE = DATA_DIR / "queue.yaml"


def load_queue() -> list[str]:
    if not QUEUE_FILE.exists():
        return []
    try:
        data = yaml.safe_load(QUEUE_FILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ValidationError(f"Invalid queue state: {exc}") from exc
    return validate_queue_data(data or [])


def save_queue(queue: list[str]) -> None:
    queue = validate_queue_data(queue)
    atomic_write_text(QUEUE_FILE, yaml.safe_dump(queue, allow_unicode=True))


def validate_queue_data(data: object) -> list[str]:
    if not isinstance(data, list):
        raise ValidationError("Invalid queue state: root must be a list")

    queue: list[str] = []
    for item in data:
        if not isinstance(item, str):
            raise ValidationError("Invalid queue state: topic ids must be strings")
        queue.append(validate_topic_id(item))

    if len(queue) != len(set(queue)):
        raise ValidationError("Invalid queue state: duplicate topic ids")
    return queue


def add_to_queue(topic: str) -> None:
    topic = validate_topic_id(topic)
    get_topic(topic)
    queue = load_queue()
    if topic in queue:
        log(f"Topic already in queue: {topic}")
        return
    queue.append(topic)
    save_queue(queue)
    log(f"Added to queue: {topic}")


def list_queue() -> None:
    queue = load_queue()
    if not queue:
        log("Queue is empty.")
        return
    log("Queue:")
    for index, topic in enumerate(queue, start=1):
        log(f"{index}. {topic}")


def peek_next() -> str | None:
    queue = load_queue()
    return queue[0] if queue else None


def pop_next(expected_topic: str | None = None) -> str | None:
    queue = load_queue()
    if not queue:
        return None
    if expected_topic is not None and queue[0] != expected_topic:
        raise ValidationError(
            f"Queue head changed: expected '{expected_topic}', found '{queue[0]}'"
        )
    topic = queue.pop(0)
    save_queue(queue)
    return topic


def clear_queue() -> None:
    save_queue([])
    log("Queue cleared")
