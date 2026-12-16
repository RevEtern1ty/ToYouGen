"""Expose platform-backed storage for local credentials."""

from core.infrastructure.security.platform_secret_store import (
    PlatformSecretStore,
)

__all__ = ["PlatformSecretStore"]
