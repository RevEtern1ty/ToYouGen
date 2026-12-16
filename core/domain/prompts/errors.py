"""Report invalid or inconsistent prompt template data."""

from exceptions.base import ToYouGenError
from exceptions.validation import ValidationError


class PromptError(ToYouGenError):
    """Base error for prompt-template operations."""


class PromptIntegrityError(ValidationError):
    """Raised when a persisted prompt record is corrupt or inconsistent."""


class UnsupportedPromptSchemaError(PromptIntegrityError):
    """Raised when a prompt record uses an unsupported schema version."""


class PromptRenderError(ValidationError):
    """Raised when a template cannot be rendered safely."""
