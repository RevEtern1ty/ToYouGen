"""Check voice profiles, provider requests and opt-in synthesis."""

from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import wave

import pytest

from core.domain.audio import (
    AudioGenerationRequest,
    PronunciationEntry,
    VoiceProfile,
)
from core.production.audio.providers.base import AudioProviderError
from core.production.audio.providers.elevenlabs_provider import (
    ELEVENLABS_API_ROOT,
    ElevenLabsAudioProvider,
)
from core.production.audio.providers.mock_provider import MockAudioProvider


def _request(*, provider: str = "elevenlabs") -> AudioGenerationRequest:
    profile = VoiceProfile(
        provider=provider,
        model=(
            "eleven_multilingual_v2"
            if provider == "elevenlabs"
            else "mock-narrator-v1"
        ),
        voice_id="voice_123",
        voice_name="Narrator",
        language="en",
        output_format=(
            "mp3_44100_128" if provider == "elevenlabs" else "wav_44100"
        ),
    )
    return AudioGenerationRequest(
        topic="demo",
        final_script_revision_id="rev_final",
        scene_id="scene_001",
        scene_script_revision_id="rev_scene",
        text="Apollo Eleven reached the Moon.",
        effective_text="Apollo 11 reached the Moon.",
        profile=profile,
        previous_text="The mission began.",
        next_text="The crew returned.",
        pronunciation_entry_ids=("pron_apollo",),
    )


class _Response:
    def __init__(self, payload: dict, headers: dict[str, str] | None = None):
        self.payload = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, _limit: int) -> bytes:
        return self.payload


def _success_response() -> _Response:
    return _Response(
        {
            "audio_base64": base64.b64encode(b"ID3-valid-audio").decode(),
            "alignment": {
                "characters": ["H", "i"],
                "character_start_times_seconds": [0.0, 0.1],
                "character_end_times_seconds": [0.1, 0.2],
            },
        },
        {
            "request-id": "req_123",
            "character-cost": "28",
            "x-trace-id": "trace_123",
        },
    )


def test_audio_request_fingerprint_covers_text_profile_and_pronunciation():
    request = _request()
    changed = AudioGenerationRequest(
        **{
            **request.__dict__,
            "pronunciation_entry_ids": ("pron_moon",),
        }
    )

    assert request.text_sha256 != "0" * 64
    assert request.request_fingerprint != changed.request_fingerprint
    assert request.to_dict()["profile"]["voice_id"] == "voice_123"


def test_pronunciation_entry_rejects_unknown_fields():
    with pytest.raises(Exception, match="unknown pronunciation entry fields"):
        PronunciationEntry.from_dict(
            {
                "entry_id": "pron_demo",
                "term": "Demo",
                "replacement": "Deh-mo",
                "language": "en",
                "legacy": True,
            }
        )


def test_mock_provider_returns_decodable_deterministic_wav():
    response = MockAudioProvider(monotonic=lambda: 1.0).synthesize(
        _request(provider="mock")
    )

    with wave.open(io.BytesIO(response.audio_bytes), "rb") as audio:
        assert audio.getframerate() == 44100
        assert audio.getnchannels() == 1
        assert audio.getnframes() > 0
    assert response.request_id.startswith("mock-")
    assert response.alignment["characters"]


def test_elevenlabs_request_mapping_and_response_metadata():
    calls = []

    def urlopen(http_request, timeout):
        calls.append((http_request, timeout))
        return _success_response()

    response = ElevenLabsAudioProvider(
        api_key="tts-secret",
        urlopen=urlopen,
        monotonic=lambda: 2.0,
    ).synthesize(_request())

    assert len(calls) == 1
    http_request, timeout = calls[0]
    assert timeout == 60
    assert http_request.full_url == (
        ELEVENLABS_API_ROOT
        + "/text-to-speech/voice_123/with-timestamps"
        + "?output_format=mp3_44100_128"
    )
    headers = {key.casefold(): value for key, value in http_request.header_items()}
    assert headers["xi-api-key"] == "tts-secret"
    payload = json.loads(http_request.data.decode("utf-8"))
    assert payload == {
        "text": "Apollo 11 reached the Moon.",
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75,
            "style": 0.0,
            "use_speaker_boost": True,
            "speed": 1.0,
        },
        "previous_text": "The mission began.",
        "next_text": "The crew returned.",
    }
    assert response.request_id == "req_123"
    assert response.character_cost == 28
    assert response.response_metadata["trace_id"] == "trace_123"
    assert response.alignment["characters"] == ["H", "i"]


def test_elevenlabs_rate_limit_retries_and_honors_retry_after():
    calls = []
    sleeps = []

    def urlopen(_request, timeout):
        assert timeout == 60
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                "https://api.elevenlabs.io",
                429,
                "rate limited",
                {"retry-after": "1.25", "request-id": "req_rate"},
                io.BytesIO(
                    json.dumps(
                        {
                            "detail": {
                                "type": "rate_limit_error",
                                "code": "rate_limit_exceeded",
                                "message": "Try later",
                            }
                        }
                    ).encode()
                ),
            )
        return _success_response()

    response = ElevenLabsAudioProvider(
        api_key="tts-secret",
        retry_count=1,
        urlopen=urlopen,
        sleep=sleeps.append,
        monotonic=lambda: 1.0,
    ).synthesize(_request())

    assert response.attempt_count == 2
    assert sleeps == [1.25]


def test_elevenlabs_auth_error_is_not_retried_and_redacts_secret():
    secret = "tts-secret-value"
    calls = []

    def urlopen(_request, timeout):
        assert timeout == 60
        calls.append(1)
        raise urllib.error.HTTPError(
            "https://api.elevenlabs.io",
            401,
            "unauthorized",
            {"request-id": "req_auth"},
            io.BytesIO(
                json.dumps(
                    {
                        "detail": {
                            "status": "invalid_api_key",
                            "message": "Invalid " + secret,
                        }
                    }
                ).encode()
            ),
        )

    provider = ElevenLabsAudioProvider(
        api_key=secret,
        retry_count=3,
        urlopen=urlopen,
        sleep=lambda _: pytest.fail("auth errors must not retry"),
    )
    with pytest.raises(AudioProviderError) as captured:
        provider.synthesize(_request())

    assert captured.value.code == "invalid_api_key"
    assert captured.value.retryable is False
    assert calls == [1]
    assert secret not in str(captured.value)
    assert secret not in str(provider.last_error_body)
    assert "[REDACTED]" in str(provider.last_error_body)


def test_elevenlabs_rejects_wrong_content_type():
    response = _success_response()
    response.headers["content-type"] = "audio/mpeg"
    provider = ElevenLabsAudioProvider(
        api_key="tts-secret",
        urlopen=lambda request, timeout: response,
        retry_count=0,
    )

    with pytest.raises(AudioProviderError) as captured:
        provider.synthesize(_request())

    assert captured.value.code == "wrong_content_type"
    assert provider.last_error_body is not None


@pytest.mark.skipif(
    os.environ.get("TOYOUGEN_ELEVENLABS_SMOKE") != "1"
    or not os.environ.get("ELEVENLABS_API_KEY")
    or not os.environ.get("TOYOUGEN_ELEVENLABS_VOICE_ID"),
    reason="paid ElevenLabs smoke test is explicitly opt-in",
)
def test_paid_elevenlabs_smoke_is_opt_in():
    voice_id = os.environ["TOYOUGEN_ELEVENLABS_VOICE_ID"]
    request = _request()
    request = AudioGenerationRequest(
        **{
            **request.__dict__,
            "text": "ToYouGen provider smoke check.",
            "effective_text": "ToYouGen provider smoke check.",
            "profile": VoiceProfile(
                provider="elevenlabs",
                model="eleven_multilingual_v2",
                voice_id=voice_id,
                voice_name="Smoke test voice",
                language="en",
                output_format="mp3_44100_128",
            ),
        }
    )
    response = ElevenLabsAudioProvider(retry_count=0).synthesize(request)
    assert response.audio_bytes
