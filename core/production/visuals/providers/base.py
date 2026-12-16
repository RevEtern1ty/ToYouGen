"""Define the request and response contract for visual providers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from core.domain.visuals import VisualPromptRevision


@dataclass(frozen=True)
class VisualProviderResponse:
    content: bytes
    filename: str
    provider: str
    model: str
    seed: int | None
    source_url: str | None = None


class VisualProvider(Protocol):
    def generate(
        self,
        prompt: VisualPromptRevision,
        *,
        seed: int | None = None,
    ) -> VisualProviderResponse:
        ...
