"""Enumerate the supported topic lifecycle states."""

from enum import Enum


class TopicStatus(str, Enum):
    DRAFT = "draft"
    SUGGESTED = "suggested"
    APPROVED = "approved"
    READY = "ready"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"
    ARCHIVED = "archived"


ALLOWED_STATUSES = {status.value for status in TopicStatus}
