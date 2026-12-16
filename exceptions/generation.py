"""Identify provider and generation failures for CLI callers."""

from .base import ToYouGenError

class GenerationError(ToYouGenError):
    exit_code = 3