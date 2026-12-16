"""Expose the topic registry operations used by existing clients."""

from core.infrastructure.storage.topic_registry import (
    list_topics,
    get_topic,
    register_topic,
    update_status,
    is_runnable,
    ALLOWED_STATUSES,
)

__all__ = [
    "ALLOWED_STATUSES",
    "get_topic",
    "is_runnable",
    "list_topics",
    "register_topic",
    "update_status",
]
