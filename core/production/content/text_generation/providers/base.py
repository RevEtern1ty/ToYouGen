from __future__ import annotations

from typing import Any, Protocol

_MISSING = object()


class TextGenerationProvider(Protocol):
    def generate_text(
        self,
        prompt: str,
        *,
        purpose: str,
        config: object | None = None,
    ) -> str:
        """
        Generate text for a structured text generation purpose.
        """


def get_config_value(config: object | None, dotted_path: str, default: Any) -> Any:
    if config is None or not dotted_path:
        return default

    value: Any = config
    for key in dotted_path.split("."):
        if isinstance(value, dict):
            if key not in value:
                return default
            value = value[key]
            if value is None:
                return default
            continue

        if not hasattr(value, key):
            return default
        value = getattr(value, key)
        if value is None:
            return default

    return value


def get_provider_name(config: object | None) -> str:
    provider = get_config_value(config, "script.generation.provider", "mock")
    if not isinstance(provider, str) or not provider.strip():
        return "mock"
    return provider.strip().lower()


def require_prompt(prompt: str) -> str:
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    return prompt


def require_purpose(purpose: str) -> str:
    if not isinstance(purpose, str) or not purpose.strip():
        raise ValueError("purpose must be a non-empty string")
    return purpose.strip()
