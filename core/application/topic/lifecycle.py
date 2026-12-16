"""Check whether the current topic state permits the requested operation."""

from core.infrastructure.storage.topic_registry import get_topic
from exceptions.validation import ValidationError


INITIAL_REAL_RUN_STATUSES = frozenset({"approved", "ready"})
RESUME_REAL_RUN_STATUSES = frozenset({"approved", "ready", "error", "done"})


def validate_topic_lifecycle(
    topic: str,
    *,
    mock: bool,
    dry_run: bool = False,
    resume_from: str | None = None,
) -> str | None:
    """Validate registry status for a mutating REAL pipeline run."""
    if mock or dry_run:
        return None

    status = get_topic(topic).status
    allowed = (
        RESUME_REAL_RUN_STATUSES
        if resume_from is not None
        else INITIAL_REAL_RUN_STATUSES
    )

    if status not in allowed:
        operation = "resume/update" if resume_from is not None else "initial run"
        raise ValidationError(
            f"Topic '{topic}' cannot start REAL {operation} from status "
            f"'{status}'. Allowed: {sorted(allowed)}"
        )

    return status
