"""Translate text generation requests to the OpenAI Responses API."""

from __future__ import annotations

import json
import os
import random
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from core.infrastructure.security import PlatformSecretStore
from core.domain.config.url_validation import (
    require_remote_consent,
    require_remote_https_endpoint,
)
from core.infrastructure.network import EndpointScope, open_provider_request
from core.infrastructure.storage.paths import SECRETS_DIR
from core.domain.pricing import PricingCatalog, default_pricing_catalog
from core.production.content.text_generation.providers.base import (
    ProviderError,
    TextProviderRequest,
    TextProviderResponse,
    TextProviderUsage,
    get_config_value,
    require_prompt,
    require_purpose,
)


OPENAI_RESPONSES_ENDPOINT = "https://api.openai.com/v1/responses"
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
_RETRYABLE_STATUS_CODES = frozenset({408, 409, 429, 500, 502, 503, 504})
class OpenAIResponsesTextProvider:
    """OpenAI Responses API provider with bounded, observable retries."""

    name = "openai"

    def __init__(
        self,
        config: object | None = None,
        *,
        api_key: str | None = None,
        secrets_path: Path | None = None,
        urlopen: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] | None = None,
        monotonic: Callable[[], float] | None = None,
        random_value: Callable[[], float] | None = None,
        resolver: Callable[..., Any] = socket.getaddrinfo,
        pricing_catalog: PricingCatalog | None = None,
    ) -> None:
        endpoint = str(
            get_config_value(
                config,
                "script.generation.endpoint",
                OPENAI_RESPONSES_ENDPOINT,
            )
        ).strip()
        endpoint = require_remote_https_endpoint(
            endpoint,
            "script.generation.endpoint",
        )
        if endpoint != OPENAI_RESPONSES_ENDPOINT:
            raise ValueError(
                "OpenAI provider endpoint must be " + OPENAI_RESPONSES_ENDPOINT
            )
        self.endpoint = endpoint
        self.remote_consent_host = require_remote_consent(
            endpoint,
            get_config_value(
                config,
                "script.generation.remote_consent_host",
                "",
            ),
            "script.generation.endpoint",
        )
        self.model = _required_text(
            get_config_value(
                config,
                "script.generation.model",
                "gpt-5.6-sol",
            ),
            "script.generation.model",
        )
        self.timeout_sec = _positive_float(
            get_config_value(config, "script.generation.timeout_sec", 60),
            "script.generation.timeout_sec",
        )
        self.temperature = _temperature(
            get_config_value(config, "script.generation.temperature", 0.7)
        )
        configured_retries = get_config_value(config, "pipeline.retry_count", 2)
        self.retry_count = min(_non_negative_int(configured_retries), 5)
        self._api_key = _resolve_api_key(
            api_key,
            secrets_path or SECRETS_DIR / "secrets.json",
        )
        self._urlopen = urlopen
        self._resolver = resolver
        self._pricing_catalog = pricing_catalog or default_pricing_catalog()
        self._sleep = sleep or time.sleep
        self._monotonic = monotonic or time.monotonic
        self._random = random_value or random.random
        self.last_raw_response: str | None = None
        self.last_response: TextProviderResponse | None = None
        self.last_error: ProviderError | None = None

    def generate(self, request: TextProviderRequest) -> TextProviderResponse:
        self.last_raw_response = None
        self.last_response = None
        self.last_error = None
        started = self._monotonic()
        last_error: ProviderError | None = None
        for attempt in range(1, self.retry_count + 2):
            try:
                raw, request_id = self._request(request)
                payload = _parse_payload(raw)
                model = str(payload.get("model") or request.model)
                usage = _usage(payload.get("usage"))
                cost_estimate = self._pricing_catalog.estimate(
                    "openai",
                    model,
                    {
                        "input_tokens": max(
                            0,
                            usage.input_tokens - usage.cached_input_tokens,
                        ),
                        "cached_input_tokens": usage.cached_input_tokens,
                        "output_tokens": usage.output_tokens,
                    },
                )
                response = TextProviderResponse(
                    text=_response_text(payload),
                    provider=self.name,
                    model=model,
                    response_id=_optional_text(payload.get("id")),
                    request_id=request_id,
                    elapsed_ms=max(
                        0,
                        round((self._monotonic() - started) * 1000),
                    ),
                    attempt_count=attempt,
                    usage=usage,
                    estimated_cost_usd=cost_estimate.amount_usd,
                    cost_estimate=cost_estimate.to_dict(),
                    raw_response=raw,
                )
                self.last_response = response
                return response
            except ProviderError as exc:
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

    def generate_text(
        self,
        prompt: str,
        *,
        purpose: str,
        config: object | None = None,
    ) -> str:
        response = self.generate(
            TextProviderRequest(
                system_message="Return only the requested structured JSON.",
                user_message=require_prompt(prompt),
                purpose=require_purpose(purpose),
                model=self.model,
                timeout_sec=self.timeout_sec,
                temperature=self.temperature,
            )
        )
        return response.text

    def _request(self, request: TextProviderRequest) -> tuple[str, str | None]:
        payload: dict[str, Any] = {
            "model": request.model,
            "input": [
                {
                    "role": "system",
                    "content": [
                        {"type": "input_text", "text": request.system_message}
                    ],
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": request.user_message}
                    ],
                },
            ],
            "temperature": request.temperature,
            "store": False,
            "metadata": _safe_metadata(request.metadata, request.purpose),
        }
        if request.response_schema is not None:
            payload["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": f"toyougen_{request.purpose}",
                    "strict": True,
                    "schema": request.response_schema,
                }
            }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        http_request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with open_provider_request(
                http_request,
                timeout=request.timeout_sec,
                scope=EndpointScope.REMOTE_HTTP,
                consent_host=self.remote_consent_host,
                resolver=self._resolver,
                urlopen=self._urlopen,
            ) as response:
                raw_bytes = response.read(MAX_RESPONSE_BYTES + 1)
                request_id = _response_header(response, "x-request-id")
                content_type = _response_header(response, "content-type")
        except urllib.error.HTTPError as exc:
            with exc:
                raw = _redact(_read_error_body(exc), self._api_key)
            self.last_raw_response = raw or None
            request_id = _header(exc.headers, "x-request-id")
            retry_after = _retry_after(exc.headers)
            code, message, retryable = _http_error_fields(exc.code, raw)
            raise ProviderError(
                message,
                code=code,
                status_code=exc.code,
                retryable=retryable,
                request_id=request_id,
                retry_after_sec=retry_after,
            ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise ProviderError(
                "OpenAI Responses API is unavailable",
                code="transport_error",
                retryable=True,
            ) from exc
        if len(raw_bytes) > MAX_RESPONSE_BYTES:
            self.last_raw_response = _redact(
                raw_bytes[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace")
                + f"\n[truncated after {MAX_RESPONSE_BYTES} bytes]",
                self._api_key,
            )
            raise ProviderError(
                f"OpenAI response exceeds {MAX_RESPONSE_BYTES} bytes",
                code="response_too_large",
            )
        if content_type and not _is_json_content_type(content_type):
            self.last_raw_response = _redact(
                raw_bytes.decode("utf-8", errors="replace"),
                self._api_key,
            )
            raise ProviderError(
                "OpenAI response Content-Type must be JSON",
                code="wrong_content_type",
            )
        raw = _redact(
            raw_bytes.decode("utf-8", errors="replace"),
            self._api_key,
        )
        self.last_raw_response = raw
        return raw, request_id


def _resolve_api_key(explicit: str | None, secrets_path: Path) -> str:
    candidate = explicit or os.environ.get("OPENAI_API_KEY")
    if candidate and candidate.strip():
        return candidate.strip()
    if secrets_path.is_file():
        candidate = PlatformSecretStore(
            secrets_path,
            allowed_fields={"text_api_key", "tts_api_key"},
        ).get("text_api_key")
        if candidate and candidate.strip():
            return candidate.strip()
    raise ValueError(
        "OpenAI API key is not configured; set OPENAI_API_KEY or Text API key"
    )


def _parse_payload(raw: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError(
            "OpenAI response is not valid JSON",
            code="invalid_response",
        ) from exc
    if not isinstance(payload, dict):
        raise ProviderError(
            "OpenAI response root must be an object",
            code="invalid_response",
        )
    return payload


def _response_text(payload: dict[str, Any]) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    output = payload.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "message":
                continue
            content = item.get("content")
            if not isinstance(content, list):
                continue
            for part in content:
                if not isinstance(part, dict):
                    continue
                text = part.get("text")
                if part.get("type") == "output_text" and isinstance(text, str):
                    if text.strip():
                        return text
                refusal = part.get("refusal")
                if isinstance(refusal, str) and refusal.strip():
                    raise ProviderError(
                        "OpenAI model refused the structured response",
                        code="model_refusal",
                    )
    raise ProviderError(
        "OpenAI response does not contain output text",
        code="empty_response",
    )


def _usage(value: Any) -> TextProviderUsage:
    data = value if isinstance(value, dict) else {}
    details = data.get("input_tokens_details")
    details = details if isinstance(details, dict) else {}
    return TextProviderUsage(
        input_tokens=_token_count(data.get("input_tokens")),
        cached_input_tokens=_token_count(details.get("cached_tokens")),
        output_tokens=_token_count(data.get("output_tokens")),
        total_tokens=_token_count(data.get("total_tokens")),
    )


def _http_error_fields(status: int, raw: str) -> tuple[str, str, bool]:
    error_type = "http_error"
    detail = ""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            raw_type = error.get("type") or error.get("code")
            if isinstance(raw_type, str) and raw_type.strip():
                error_type = raw_type.strip()
            raw_message = error.get("message")
            if isinstance(raw_message, str):
                detail = raw_message.strip()
    retryable = status in _RETRYABLE_STATUS_CODES
    if error_type in {"insufficient_quota", "billing_hard_limit_reached"}:
        retryable = False
    message = f"OpenAI Responses API returned HTTP {status} ({error_type})"
    if detail:
        message += ": " + detail[:500]
    return error_type, message, retryable


def _safe_metadata(metadata: dict[str, Any], purpose: str) -> dict[str, str]:
    result = {"purpose": purpose}
    for key, value in metadata.items():
        if not isinstance(key, str):
            continue
        if key.lower() in {"api_key", "authorization", "token", "secret"}:
            continue
        if isinstance(value, (str, int, float, bool)):
            result[key[:64]] = str(value)[:512]
    return result


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read(MAX_RESPONSE_BYTES + 1)
    except OSError:
        return ""
    return body[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace")


def _retry_after(headers: Any) -> float | None:
    value = _header(headers, "retry-after")
    if value is None:
        return None
    try:
        return max(0.0, min(float(value), 60.0))
    except ValueError:
        return None


def _response_header(response: Any, name: str) -> str | None:
    return _header(getattr(response, "headers", None), name)


def _is_json_content_type(value: str) -> bool:
    media_type = value.partition(";")[0].strip().casefold()
    return media_type == "application/json" or media_type.endswith("+json")


def _header(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    getter = getattr(headers, "get", None)
    value = getter(name) if callable(getter) else None
    if value is None and isinstance(headers, dict):
        expected = name.lower()
        value = next(
            (
                candidate
                for key, candidate in headers.items()
                if str(key).lower() == expected
            ),
            None,
        )
    return str(value) if value else None


def _required_text(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _positive_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a number") from exc
    if result <= 0:
        raise ValueError(f"{field_name} must be > 0")
    return result


def _temperature(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError("script.generation.temperature must be a number")
    result = _positive_float(value, "script.generation.temperature") if value else 0.0
    if not 0 <= result <= 2:
        raise ValueError("script.generation.temperature must be between 0 and 2")
    return result


def _non_negative_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("pipeline.retry_count must be a non-negative integer")
    return value


def _token_count(value: Any) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _optional_text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _redact(value: str, secret: str) -> str:
    return value.replace(secret, "[REDACTED]") if secret else value
