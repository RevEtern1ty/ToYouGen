from __future__ import annotations

from core.production.content.text_generation.providers.base import (
    TextGenerationProvider,
    get_config_value,
    get_provider_name,
)
from core.production.content.text_generation.providers.local_http_provider import (
    LocalHttpTextProvider,
)
from core.production.content.text_generation.providers.mock_provider import (
    MockTextProvider,
)


def create_text_generation_provider(
    config: object | None = None,
    *,
    mock: bool = False,
) -> TextGenerationProvider:
    provider = resolve_text_generation_provider_name(config, mock=mock)
    if provider == "mock":
        return MockTextProvider()
    if provider == "local_http":
        return LocalHttpTextProvider(config)

    raise AssertionError(f"Unsupported resolved text provider: {provider}")


def resolve_text_generation_provider_name(
    config: object | None = None,
    *,
    mock: bool = False,
) -> str:
    if mock:
        return "mock"

    provider = get_provider_name(config)
    if provider == "mock":
        raise ValueError(
            "REAL mode cannot use script.generation.provider=mock; "
            "configure local_http or run with --mock"
        )
    if provider == "local_http":
        return provider

    raise ValueError(
        "script.generation.provider must be one of: mock, local_http"
    )


__all__ = [
    "LocalHttpTextProvider",
    "MockTextProvider",
    "TextGenerationProvider",
    "create_text_generation_provider",
    "get_config_value",
    "get_provider_name",
    "resolve_text_generation_provider_name",
]
