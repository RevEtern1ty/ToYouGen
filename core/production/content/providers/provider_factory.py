from __future__ import annotations

from typing import Any

from core.production.content.providers.base import TextProvider
from core.production.content.providers.local_llm_provider import LocalLLMProvider
from core.production.content.providers.mock_text_provider import MockTextProvider


_MISSING = object()


def create_text_provider(config: Any, mock: bool = False) -> TextProvider:
    if mock:
        return MockTextProvider()

    text_config = _resolve_text_config(config)
    provider = _provider_name(text_config)

    if provider == "mock":
        return MockTextProvider()
    if provider == "local_llm":
        return LocalLLMProvider(text_config)
    if provider == "openai":
        raise NotImplementedError("OpenAI text provider is not implemented yet")

    raise ValueError(
        "text.provider must be one of: mock, local_llm, openai"
    )


def _resolve_text_config(config: Any) -> Any:
    text_config = _config_value(config, "text")
    if text_config is not _MISSING:
        return text_config
    return config


def _provider_name(text_config: Any) -> str:
    provider = _config_value(text_config, "provider")
    if not isinstance(provider, str) or not provider.strip():
        raise ValueError("text.provider must be a non-empty string")
    return provider.strip().lower()


def _config_value(config: Any, name: str) -> Any:
    if isinstance(config, dict) and name in config:
        return config[name]
    if hasattr(config, name):
        return getattr(config, name)
    return _MISSING
