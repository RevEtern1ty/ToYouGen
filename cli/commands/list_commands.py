"""Display the registered topics and their lifecycle states."""

from core.infrastructure.logging.logger import log
from core.infrastructure.storage.topic_registry import list_topics


def cmd_list() -> None:
    """
    List all topics stored in the topic registry.
    """

    topics = list_topics()

    if not topics:
        log("No topics found.")
        return

    log("Available topics:")

    for topic_id, entry in topics.items():
        log(
            f"- {topic_id:<15} "
            f"[{entry.status:<10}] "
            f"{entry.title}")
