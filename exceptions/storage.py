"""Identify failures while reading or writing project data."""

from .base import ToYouGenError

class StorageError(ToYouGenError):
    exit_code = 4