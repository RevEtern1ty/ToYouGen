from enum import Enum


class TopicStatus(str, Enum):
    DRAFT = "draft"
    SUGGESTED = "suggested"
    APPROVED = "approved"
    READY = "ready"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


ALLOWED_STATUSES = {status.value for status in TopicStatus}