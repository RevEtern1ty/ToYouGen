"""Accept operator-supplied narration as a provider result."""

from __future__ import annotations

import time
from typing import Callable

from core.domain.audio import AudioGenerationRequest
from core.production.audio.providers.base import AudioProviderResponse


class ManualImportAudioProvider:
    name = "manual"

    def __init__(
        self,
        *,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self._monotonic = monotonic or time.monotonic

    def synthesize(self, request: AudioGenerationRequest) -> AudioProviderResponse:
        raise ValueError(
            "manual audio provider requires import_audio with source bytes"
        )

    def import_audio(
        self,
        request: AudioGenerationRequest,
        *,
        audio_bytes: bytes,
        audio_format: str,
        sample_rate_hz: int,
        channels: int,
    ) -> AudioProviderResponse:
        started = self._monotonic()
        if not isinstance(audio_bytes, bytes) or not audio_bytes:
            raise ValueError("manual audio bytes must not be empty")
        return AudioProviderResponse(
            audio_bytes=audio_bytes,
            provider=self.name,
            model="manual-import",
            voice=request.profile.voice_id,
            audio_format=audio_format,
            sample_rate_hz=sample_rate_hz,
            channels=channels,
            elapsed_ms=max(
                0,
                round((self._monotonic() - started) * 1000),
            ),
            attempt_count=1,
            character_cost=None,
            response_metadata={"manual_import": True},
        )
