"""Request speech from ElevenLabs and normalize its response."""

from __future__ import annotations

import base64
import json
import os
import random
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from core.domain.audio import AudioGenerationRequest
from core.infrastructure.security import PlatformSecretStore
from core.infrastructure.storage.paths import SECRETS_DIR
from core.domain.pricing import PricingCatalog, default_pricing_catalog
from core.production.audio.providers.base import (
    AudioProviderError,
    AudioProviderResponse,
)


ELEVENLABS_API_ROOT = "https://api.elevenlabs.io/v1"
MAX_RESPONSE_BYTES = 100 * 1024 * 1024
MAX_AUDIO_BYTES = 70 * 1024 * 1024
_RETRYABLE_STATUS_CODES = frozenset({408, 409, 429, 500, 502, 503, 504})
_NON_RETRYABLE_ERROR_CODES = frozenset(
    {
        "authentication_error",
        "authorization_error",
        "insufficient_credits",
        "invalid_api_key",
        "model_access_denied",
        "payment_required",
        "quota_exceeded",
        "voice_not_found",
    }
)


class ElevenLabsAudioProvider:
    """ElevenLabs TTS-with-timestamps provider with bounded retries."""

    name = "elevenlabs"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_root: str = ELEVENLABS_API_ROOT,
        timeout_sec: float = 60,
        retry_count: int = 2,
        secrets_path: Path | None = None,
        urlopen: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] | None = None,
        monotonic: Callable[[], float] | None = None,
        random_value: Callable[[], float] | None = None,
        pricing_catalog: PricingCatalog | None = None,
    ) -> None:
        if api_root.rstrip("/") != ELEVENLABS_API_ROOT:
            raise ValueError(
                "ElevenLabs API root must be " + ELEVENLABS_API_ROOT
            )
        if isinstance(timeout_sec, bool) or float(timeout_sec) <= 0:
            raise ValueError("timeout_sec must be > 0")
        if (
            isinstance(retry_count, bool)
            or not isinstance(retry_count, int)
            or not 0 <= retry_count <= 5
        ):
            raise ValueError("retry_count must be between 0 and 5")
        self.api_root = ELEVENLABS_API_ROOT
        self.timeout_sec = float(timeout_sec)
        self.retry_count = retry_count
        self._api_key = _resolve_api_key(
            api_key,
            secrets_path or SECRETS_DIR / "secrets.json",
        )
        self._urlopen = urlopen or urllib.request.urlopen
        self._sleep = sleep or time.sleep
        self._monotonic = monotonic or time.monotonic
        self._random = random_value or random.random
        self._pricing_catalog = pricing_catalog or default_pricing_catalog()
        self.last_response: AudioProviderResponse | None = None
        self.last_error: AudioProviderError | None = None
        self.last_error_body: str | None = None

    def synthesize(
        self,
        request: AudioGenerationRequest,
    ) -> AudioProviderResponse:
        if request.profile.provider != self.name:
            raise ValueError("voice profile does not select ElevenLabs")
        self.last_response = None
        self.last_error = None
        self.last_error_body = None
        started = self._monotonic()
        last_error: AudioProviderError | None = None
        for attempt in range(1, self.retry_count + 2):
            try:
                payload, headers = self._request(request)
                audio_bytes = _audio_bytes(payload)
                audio_format, sample_rate = _output_format(
                    request.profile.output_format
                )
                cost_estimate = self._pricing_catalog.estimate(
                    "elevenlabs",
                    request.profile.model,
                    {"characters": len(request.effective_text)},
                )
                response = AudioProviderResponse(
                    audio_bytes=audio_bytes,
                    provider=self.name,
                    model=request.profile.model,
                    voice=request.profile.voice_id,
                    audio_format=audio_format,
                    sample_rate_hz=sample_rate,
                    channels=request.profile.channels,
                    elapsed_ms=max(
                        0,
                        round((self._monotonic() - started) * 1000),
                    ),
                    attempt_count=attempt,
                    request_id=(
                        _header(headers, "request-id")
                        or _header(headers, "x-request-id")
                    ),
                    character_cost=_header_int(headers, "character-cost"),
                    estimated_cost_usd=cost_estimate.amount_usd,
                    cost_estimate=cost_estimate.to_dict(),
                    alignment=_alignment(payload),
                    response_metadata={
                        "trace_id": _header(headers, "x-trace-id"),
                        "request_fingerprint": request.request_fingerprint,
                        "response_keys": sorted(payload),
                    },
                )
                self.last_response = response
                return response
            except AudioProviderError as exc:
                last_error = exc
                self.last_error = exc
                if not exc.retryable or attempt > self.retry_count:
                    raise
                delay = (
                    exc.retry_after_sec
                    if exc.retry_after_sec is not None
                    else min(8.0, 0.5 * (2 ** (attempt - 1)))
                    + (self._random() * 0.25)
                )
                self._sleep(delay)
        assert last_error is not None
        raise last_error

    def _request(
        self,
        request: AudioGenerationRequest,
    ) -> tuple[dict[str, Any], Any]:
        voice_id = urllib.parse.quote(request.profile.voice_id, safe="")
        query = urllib.parse.urlencode(
            {"output_format": request.profile.output_format}
        )
        endpoint = (
            f"{self.api_root}/text-to-speech/{voice_id}/with-timestamps?{query}"
        )
        body_payload: dict[str, Any] = {
            "text": request.effective_text,
            "model_id": request.profile.model,
            "voice_settings": {
                "stability": request.profile.stability,
                "similarity_boost": request.profile.similarity_boost,
                "style": request.profile.style,
                "use_speaker_boost": request.profile.speaker_boost,
                "speed": request.profile.speed,
            },
        }
        if request.previous_text:
            body_payload["previous_text"] = request.previous_text
        if request.next_text:
            body_payload["next_text"] = request.next_text
        body = json.dumps(body_payload, ensure_ascii=False).encode("utf-8")
        http_request = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "xi-api-key": self._api_key,
            },
            method="POST",
        )
        try:
            with self._urlopen(
                http_request,
                timeout=self.timeout_sec,
            ) as response:
                raw_bytes = response.read(MAX_RESPONSE_BYTES + 1)
                headers = getattr(response, "headers", None)
        except urllib.error.HTTPError as exc:
            with exc:
                raw = _redact(_read_error_body(exc), self._api_key)
            self.last_error_body = raw or None
            request_id = (
                _header(exc.headers, "request-id")
                or _header(exc.headers, "x-request-id")
                or _error_request_id(raw)
            )
            code, message, retryable = _http_error_fields(exc.code, raw)
            raise AudioProviderError(
                message,
                code=code,
                status_code=exc.code,
                retryable=retryable,
                request_id=request_id,
                retry_after_sec=_retry_after(exc.headers),
            ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise AudioProviderError(
                "ElevenLabs TTS API is unavailable",
                code="transport_error",
                retryable=True,
            ) from exc
        if len(raw_bytes) > MAX_RESPONSE_BYTES:
            raise AudioProviderError(
                f"ElevenLabs response exceeds {MAX_RESPONSE_BYTES} bytes",
                code="response_too_large",
            )
        content_type = _header(headers, "content-type")
        if content_type and not _is_json_content_type(content_type):
            self.last_error_body = _redact(
                raw_bytes.decode("utf-8", errors="replace"),
                self._api_key,
            )
            raise AudioProviderError(
                "ElevenLabs response Content-Type must be JSON",
                code="wrong_content_type",
            )
        try:
            payload = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AudioProviderError(
                "ElevenLabs response is not valid JSON",
                code="invalid_response",
            ) from exc
        if not isinstance(payload, dict):
            raise AudioProviderError(
                "ElevenLabs response root must be an object",
                code="invalid_response",
            )
        return payload, headers


def _resolve_api_key(explicit: str | None, secrets_path: Path) -> str:
    candidate = explicit or os.environ.get("ELEVENLABS_API_KEY")
    if candidate and candidate.strip():
        return candidate.strip()
    if secrets_path.is_file():
        candidate = PlatformSecretStore(
            secrets_path,
            allowed_fields={"text_api_key", "tts_api_key"},
        ).get("tts_api_key")
        if candidate and candidate.strip():
            return candidate.strip()
    raise ValueError(
        "ElevenLabs API key is not configured; set ELEVENLABS_API_KEY "
        "or the TTS API key"
    )


def _audio_bytes(payload: dict[str, Any]) -> bytes:
    value = payload.get("audio_base64")
    if not isinstance(value, str) or not value:
        raise AudioProviderError(
            "ElevenLabs response does not contain audio_base64",
            code="empty_response",
        )
    try:
        audio = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise AudioProviderError(
            "ElevenLabs response contains invalid audio_base64",
            code="invalid_response",
        ) from exc
    if not audio:
        raise AudioProviderError(
            "ElevenLabs returned empty audio",
            code="empty_response",
        )
    if len(audio) > MAX_AUDIO_BYTES:
        raise AudioProviderError(
            f"ElevenLabs audio exceeds {MAX_AUDIO_BYTES} bytes",
            code="response_too_large",
        )
    return audio


def _alignment(payload: dict[str, Any]) -> dict[str, Any] | None:
    value = payload.get("normalized_alignment") or payload.get("alignment")
    if value is None:
        return None
    if not isinstance(value, dict):
        raise AudioProviderError(
            "ElevenLabs alignment must be an object",
            code="invalid_response",
        )
    characters = value.get("characters")
    starts = value.get("character_start_times_seconds")
    ends = value.get("character_end_times_seconds")
    if not all(isinstance(item, list) for item in (characters, starts, ends)):
        raise AudioProviderError(
            "ElevenLabs alignment arrays are missing",
            code="invalid_response",
        )
    if not len(characters) == len(starts) == len(ends):
        raise AudioProviderError(
            "ElevenLabs alignment arrays have different lengths",
            code="invalid_response",
        )
    return {
        "characters": list(characters),
        "character_start_times_seconds": list(starts),
        "character_end_times_seconds": list(ends),
    }


def _output_format(value: str) -> tuple[str, int]:
    parts = value.split("_")
    if len(parts) < 2:
        raise ValueError("ElevenLabs output_format is invalid")
    codec = parts[0]
    try:
        sample_rate = int(parts[1])
    except ValueError as exc:
        raise ValueError("ElevenLabs output_format sample rate is invalid") from exc
    if codec not in {"mp3", "pcm", "wav", "ulaw", "alaw", "opus"}:
        raise ValueError("ElevenLabs output_format codec is invalid")
    if not 8000 <= sample_rate <= 48000:
        raise ValueError("ElevenLabs output_format sample rate is invalid")
    return codec, sample_rate


def _is_json_content_type(value: str) -> bool:
    media_type = value.partition(";")[0].strip().casefold()
    return media_type == "application/json" or media_type.endswith("+json")


def _http_error_fields(status: int, raw: str) -> tuple[str, str, bool]:
    code = "http_error"
    detail_message = ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        detail = payload.get("detail")
        if isinstance(detail, dict):
            raw_code = detail.get("code") or detail.get("status") or detail.get(
                "type"
            )
            if isinstance(raw_code, str) and raw_code.strip():
                code = raw_code.strip()
            raw_message = detail.get("message")
            if isinstance(raw_message, str):
                detail_message = raw_message.strip()
        elif isinstance(detail, str):
            detail_message = detail.strip()
    retryable = status in _RETRYABLE_STATUS_CODES
    if code in _NON_RETRYABLE_ERROR_CODES:
        retryable = False
    message = f"ElevenLabs TTS API returned HTTP {status} ({code})"
    if detail_message:
        message += ": " + detail_message[:500]
    return code, message, retryable


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read(1024 * 1024 + 1)
    except OSError:
        return ""
    return body[: 1024 * 1024].decode("utf-8", errors="replace")


def _error_request_id(raw: str) -> str | None:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    value = detail.get("request_id") if isinstance(detail, dict) else None
    return value if isinstance(value, str) and value else None


def _retry_after(headers: Any) -> float | None:
    value = _header(headers, "retry-after")
    if value is None:
        return None
    try:
        return max(0.0, min(float(value), 60.0))
    except ValueError:
        return None


def _header_int(headers: Any, name: str) -> int | None:
    value = _header(headers, name)
    if value is None:
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    return parsed if parsed >= 0 else None


def _header(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    getter = getattr(headers, "get", None)
    value = getter(name) if callable(getter) else None
    if value is None and isinstance(headers, dict):
        expected = name.casefold()
        value = next(
            (
                candidate
                for key, candidate in headers.items()
                if str(key).casefold() == expected
            ),
            None,
        )
    return str(value) if value else None


def _redact(value: str, secret: str) -> str:
    return value.replace(secret, "[REDACTED]") if secret else value
