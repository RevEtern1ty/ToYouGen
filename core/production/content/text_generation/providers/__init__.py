"""Expose adapters for local, mock and remote text generation."""

from __future__ import annotations

from core.production.content.text_generation.providers.base import (
    ProviderError,
    TextGenerationProvider,
    TextProviderRequest,
    TextProviderResponse,
    TextProviderUsage,
    get_config_value,
    get_provider_name,
)
from core.production.content.text_generation.providers.local_http_provider import (
    LocalHttpTextProvider,
)
from core.production.content.text_generation.providers.mock_provider import (
    MockTextProvider,
)
from core.production.content.text_generation.providers.openai_responses_provider import (
    OpenAIResponsesTextProvider,
)
from core.production.content.text_generation.providers.remote_http_provider import (
    RemoteHttpTextProvider,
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
    if provider == "remote_http":
        return RemoteHttpTextProvider(config)
    if provider == "openai":
        return OpenAIResponsesTextProvider(config)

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
    if provider == "remote_http":
        return provider
    if provider == "openai":
        return provider

    raise ValueError(
        "script.generation.provider must be one of: "
        "mock, local_http, remote_http, openai"
    )


__all__ = [
    "LocalHttpTextProvider",
    "MockTextProvider",
    "OpenAIResponsesTextProvider",
    "RemoteHttpTextProvider",
    "ProviderError",
    "TextGenerationProvider",
    "TextProviderRequest",
    "TextProviderResponse",
    "TextProviderUsage",
    "create_text_generation_provider",
    "get_config_value",
    "get_provider_name",
    "resolve_text_generation_provider_name",
]
