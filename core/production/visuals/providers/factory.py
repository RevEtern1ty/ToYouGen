"""Select the configured image provider for a visual generation request."""

from __future__ import annotations

import os

from core.production.visuals.providers.base import VisualProvider
from core.production.visuals.providers.local_http_provider import (
    LocalHttpVisualProvider,
)
from core.production.visuals.providers.mock_provider import MockVisualProvider
from exceptions.validation import ValidationError


def create_visual_provider(provider: str) -> VisualProvider:
    if provider == "mock":
        return MockVisualProvider()
    if provider == "local_http":
        endpoint = os.getenv("TOYOUGEN_VISUAL_ENDPOINT", "")
        if not endpoint:
            raise ValidationError(
                "TOYOUGEN_VISUAL_ENDPOINT is required for local_http"
            )
        return LocalHttpVisualProvider(endpoint=endpoint)
    if provider == "manual":
        raise ValidationError("manual visual provider requires file import")
    raise ValidationError(f"unsupported visual provider: {provider}")
