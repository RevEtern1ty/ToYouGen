from __future__ import annotations

from core.production.visuals.providers.base import VisualProvider
from core.production.visuals.providers.mock_provider import MockVisualProvider
from exceptions.validation import ValidationError


def create_visual_provider(provider: str) -> VisualProvider:
    if provider == "mock":
        return MockVisualProvider()
    if provider == "manual":
        raise ValidationError("manual visual provider requires file import")
    raise ValidationError(f"unsupported visual provider: {provider}")
