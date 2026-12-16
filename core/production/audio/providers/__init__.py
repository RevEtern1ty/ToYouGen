"""Expose the supported sources of narration."""

from core.production.audio.providers.base import (
    AudioProvider,
    AudioProviderError,
    AudioProviderResponse,
)
from core.production.audio.providers.elevenlabs_provider import (
    ElevenLabsAudioProvider,
)
from core.production.audio.providers.factory import create_audio_provider
from core.production.audio.providers.manual_provider import (
    ManualImportAudioProvider,
)
from core.production.audio.providers.mock_provider import MockAudioProvider

__all__ = [
    "AudioProvider",
    "AudioProviderError",
    "AudioProviderResponse",
    "ElevenLabsAudioProvider",
    "ManualImportAudioProvider",
    "MockAudioProvider",
    "create_audio_provider",
]
