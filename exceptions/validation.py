"""Report rejected input and invalid application state."""

from .base import ToYouGenError

class ValidationError(ToYouGenError):
    exit_code = 2