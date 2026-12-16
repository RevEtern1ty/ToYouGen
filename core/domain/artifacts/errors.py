"""Distinguish artifact conflicts, missing records and integrity failures."""

from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError


class ArtifactError(ToYouGenError):
    """Base error for versioned artifact operations."""


class ArtifactConflictError(ArtifactError):
    """Raised when an optimistic-concurrency precondition is stale."""

    exit_code = 2


class ArtifactNotAvailableError(ValidationError):
    """Raised when no revision or legacy content is available for an artifact."""


class ArtifactIntegrityError(ValidationError):
    """Raised when a persisted artifact record is corrupt or inconsistent."""


class UnsupportedArtifactSchemaError(ArtifactIntegrityError):
    """Raised when a persisted record uses an unsupported schema version."""
