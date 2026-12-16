"""Define the provider contract for structured text requests and responses."""

from __future__ import annotations

from dataclasses import dataclass, field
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


@dataclass(frozen=True)
class TextProviderRequest:
    system_message: str
    user_message: str
    purpose: str
    model: str
    timeout_sec: float
    temperature: float
    response_schema: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        require_prompt(self.system_message)
        require_prompt(self.user_message)
        require_purpose(self.purpose)
        if not isinstance(self.model, str) or not self.model.strip():
            raise ValueError("model must be a non-empty string")
        if self.timeout_sec <= 0:
            raise ValueError("timeout_sec must be > 0")
        if not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if self.response_schema is not None and not isinstance(
            self.response_schema,
            dict,
        ):
            raise ValueError("response_schema must be an object or null")
        if not isinstance(self.metadata, dict):
            raise ValueError("metadata must be an object")


@dataclass(frozen=True)
class TextProviderUsage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def __post_init__(self) -> None:
        for value, label in (
            (self.input_tokens, "input_tokens"),
            (self.cached_input_tokens, "cached_input_tokens"),
            (self.output_tokens, "output_tokens"),
            (self.total_tokens, "total_tokens"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{label} must be a non-negative integer")

    def to_dict(self) -> dict[str, int]:
        return {
            "input_tokens": self.input_tokens,
            "cached_input_tokens": self.cached_input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class TextProviderResponse:
    text: str
    provider: str
    model: str
    elapsed_ms: int
    attempt_count: int
    raw_response: str
    response_id: str | None = None
    request_id: str | None = None
    usage: TextProviderUsage = field(default_factory=TextProviderUsage)
    estimated_cost_usd: float | None = None
    cost_estimate: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        require_prompt(self.text)
        if self.elapsed_ms < 0:
            raise ValueError("elapsed_ms must be non-negative")
        if self.attempt_count < 1:
            raise ValueError("attempt_count must be >= 1")
        if self.cost_estimate is not None and not isinstance(
            self.cost_estimate,
            dict,
        ):
            raise ValueError("cost_estimate must be an object or null")

    def metadata_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "response_id": self.response_id,
            "request_id": self.request_id,
            "elapsed_ms": self.elapsed_ms,
            "attempt_count": self.attempt_count,
            "usage": self.usage.to_dict(),
            "estimated_cost_usd": self.estimated_cost_usd,
            "cost_estimate": (
                dict(self.cost_estimate)
                if self.cost_estimate is not None
                else None
            ),
        }


class ProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: str,
        status_code: int | None = None,
        retryable: bool = False,
        request_id: str | None = None,
        retry_after_sec: float | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.retryable = retryable
        self.request_id = request_id
        self.retry_after_sec = retry_after_sec

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": str(self),
            "status_code": self.status_code,
            "retryable": self.retryable,
            "request_id": self.request_id,
            "retry_after_sec": self.retry_after_sec,
        }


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
