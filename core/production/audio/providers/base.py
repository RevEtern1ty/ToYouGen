"""Define the speech synthesis request and provider interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from core.domain.audio import AudioGenerationRequest


class AudioProvider(Protocol):
    name: str

    def synthesize(
        self,
        request: AudioGenerationRequest,
    ) -> "AudioProviderResponse":
        ...


@dataclass(frozen=True)
class AudioProviderResponse:
    audio_bytes: bytes
    provider: str
    model: str
    voice: str
    audio_format: str
    sample_rate_hz: int
    channels: int
    elapsed_ms: int
    attempt_count: int
    request_id: str | None = None
    character_cost: int | None = None
    estimated_cost_usd: float | None = None
    cost_estimate: dict[str, Any] | None = None
    alignment: dict[str, Any] | None = None
    response_metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.audio_bytes, bytes) or not self.audio_bytes:
            raise ValueError("audio_bytes must be non-empty bytes")
        for value, name in (
            (self.provider, "provider"),
            (self.model, "model"),
            (self.voice, "voice"),
            (self.audio_format, "audio_format"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string")
        if self.sample_rate_hz <= 0:
            raise ValueError("sample_rate_hz must be > 0")
        if self.channels not in {1, 2}:
            raise ValueError("channels must be 1 or 2")
        if self.elapsed_ms < 0:
            raise ValueError("elapsed_ms must be non-negative")
        if self.attempt_count < 1:
            raise ValueError("attempt_count must be >= 1")
        if self.character_cost is not None and self.character_cost < 0:
            raise ValueError("character_cost must be non-negative or null")
        if self.estimated_cost_usd is not None and self.estimated_cost_usd < 0:
            raise ValueError("estimated_cost_usd must be non-negative or null")
        if self.cost_estimate is not None and not isinstance(
            self.cost_estimate,
            dict,
        ):
            raise ValueError("cost_estimate must be an object or null")
        if self.alignment is not None and not isinstance(self.alignment, dict):
            raise ValueError("alignment must be an object or null")
        if not isinstance(self.response_metadata, dict):
            raise ValueError("response_metadata must be an object")

    def metadata_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "voice": self.voice,
            "audio_format": self.audio_format,
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels,
            "elapsed_ms": self.elapsed_ms,
            "attempt_count": self.attempt_count,
            "request_id": self.request_id,
            "character_cost": self.character_cost,
            "estimated_cost_usd": self.estimated_cost_usd,
            "cost_estimate": (
                dict(self.cost_estimate)
                if self.cost_estimate is not None
                else None
            ),
            "alignment": self.alignment,
            "response_metadata": dict(self.response_metadata),
        }


class AudioProviderError(RuntimeError):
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
