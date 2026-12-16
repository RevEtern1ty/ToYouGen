"""Route operator credentials through the configured secret storage backend."""

from __future__ import annotations

from typing import Any, Mapping, Protocol


class SecretStore(Protocol):
    """Application port for provider-secret persistence."""

    def get(self, field: str) -> str | None:
        """Return one secret to a trusted backend caller."""

    def status(self, fields: set[str] | frozenset[str]) -> dict[str, bool]:
        """Return configuration state without returning secret values."""

    def update(
        self,
        values: Mapping[str, str | None],
        *,
        portable_fallback_consent: bool = False,
    ) -> None:
        """Set non-empty values and delete fields whose value is null."""

    def metadata(self) -> dict[str, Any]:
        """Describe protection and migration state without secret values."""
