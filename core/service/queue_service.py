from pathlib import Path
import yaml

from core.infrastructure.storage.topic_registry import get_topic
from core.infrastructure.logging.logger import log

QUEUE_FILE = Path("data/queue.yaml")


def load_queue() -> list[str]:
    if not QUEUE_FILE.exists():
        return []
    data = yaml.safe_load(QUEUE_FILE.read_text(encoding="utf-8"))
    return data or []


def save_queue(queue: list[str]) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(
        yaml.safe_dump(queue, allow_unicode=True),
        encoding="utf-8",)


# ---------- PUBLIC API ----------

def add_to_queue(topic: str) -> None:
    get_topic(topic)  # validation

    queue = load_queue()

    if topic in queue:
        log(f"⚠ Topic already in queue: {topic}")
        return

    queue.append(topic)
    save_queue(queue)

    log(f"📥 Added to queue: {topic}")


def list_queue() -> None:
    queue = load_queue()

    if not queue:
        log("Queue is empty.")
        return

    log("📋 Queue:")
    for i, topic in enumerate(queue, start=1):
        log(f"{i}. {topic}")


def pop_next() -> str | None:
    queue = load_queue()

    if not queue:
        return None

    topic = queue.pop(0)
    save_queue(queue)

    return topic


def clear_queue() -> None:
    save_queue([])
    log("🧹 Queue cleared")