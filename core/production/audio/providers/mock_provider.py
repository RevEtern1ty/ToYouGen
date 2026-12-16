"""Produce reproducible local audio for tests and previews."""

from __future__ import annotations

import io
import math
import struct
import time
import wave
from typing import Callable

from core.domain.audio import AudioGenerationRequest
from core.production.audio.providers.base import AudioProviderResponse


class MockAudioProvider:
    name = "mock"

    def __init__(
        self,
        *,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self._monotonic = monotonic or time.monotonic

    def synthesize(
        self,
        request: AudioGenerationRequest,
    ) -> AudioProviderResponse:
        started = self._monotonic()
        duration_sec = max(
            0.4,
            min(30.0, len(request.effective_text.split()) / 2.5),
        )
        sample_rate = request.profile.sample_rate_hz
        channels = request.profile.channels
        frame_count = max(1, round(duration_sec * sample_rate))
        amplitude = 2500
        frequency = 196 + (int(request.text_sha256[:2], 16) % 90)
        frames = bytearray()
        for index in range(frame_count):
            fade = min(1.0, index / max(1, sample_rate // 20))
            fade = min(
                fade,
                (frame_count - index) / max(1, sample_rate // 20),
            )
            value = round(
                amplitude
                * max(0.0, fade)
                * math.sin(2 * math.pi * frequency * index / sample_rate)
            )
            packed = struct.pack("<h", value)
            frames.extend(packed * channels)
        output = io.BytesIO()
        with wave.open(output, "wb") as audio:
            audio.setnchannels(channels)
            audio.setsampwidth(2)
            audio.setframerate(sample_rate)
            audio.writeframes(bytes(frames))
        elapsed_ms = max(0, round((self._monotonic() - started) * 1000))
        return AudioProviderResponse(
            audio_bytes=output.getvalue(),
            provider=self.name,
            model=request.profile.model,
            voice=request.profile.voice_id,
            audio_format="wav",
            sample_rate_hz=sample_rate,
            channels=channels,
            elapsed_ms=elapsed_ms,
            attempt_count=1,
            request_id="mock-" + request.request_fingerprint[:16],
            character_cost=len(request.effective_text),
            alignment=_mock_alignment(request.effective_text, duration_sec),
            response_metadata={"deterministic": True},
        )


def _mock_alignment(text: str, duration_sec: float) -> dict[str, object]:
    characters = list(text)
    if not characters:
        return {
            "characters": [],
            "character_start_times_seconds": [],
            "character_end_times_seconds": [],
        }
    step = duration_sec / len(characters)
    starts = [round(index * step, 4) for index in range(len(characters))]
    ends = [
        round((index + 1) * step, 4)
        for index in range(len(characters))
    ]
    return {
        "characters": characters,
        "character_start_times_seconds": starts,
        "character_end_times_seconds": ends,
    }
