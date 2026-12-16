"""Select a narration provider from the resolved speech settings."""

from __future__ import annotations

from typing import Any

from core.domain.audio import VoiceProfile
from core.production.audio.providers.base import AudioProvider
from core.production.audio.providers.elevenlabs_provider import (
    ElevenLabsAudioProvider,
)
from core.production.audio.providers.manual_provider import (
    ManualImportAudioProvider,
)
from core.production.audio.providers.mock_provider import MockAudioProvider


def create_audio_provider(
    profile: VoiceProfile,
    *,
    api_key: str | None = None,
    timeout_sec: float = 60,
    retry_count: int = 2,
    **provider_options: Any,
) -> AudioProvider:
    if profile.provider == "mock":
        return MockAudioProvider(**_selected(provider_options, {"monotonic"}))
    if profile.provider == "manual":
        return ManualImportAudioProvider(
            **_selected(provider_options, {"monotonic"})
        )
    if profile.provider == "elevenlabs":
        return ElevenLabsAudioProvider(
            api_key=api_key,
            timeout_sec=timeout_sec,
            retry_count=retry_count,
            **provider_options,
        )
    raise ValueError(f"unsupported audio provider: {profile.provider}")


def _selected(values: dict[str, Any], names: set[str]) -> dict[str, Any]:
    return {name: value for name, value in values.items() if name in names}
