"""Send text generation requests to a configured local HTTP endpoint."""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any

from core.domain.config.url_validation import require_loopback_endpoint
from core.infrastructure.network import EndpointScope, open_provider_request
from core.production.content.text_generation.providers.base import (
    get_config_value,
    require_prompt,
    require_purpose,
)

_MISSING = object()
MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class LocalHttpTextProvider:
    """
    Structured text provider for local HTTP LLM endpoints.
    """

    def __init__(
        self,
        config: object | None = None,
        *,
        urlopen: Any = None,
        resolver: Any = socket.getaddrinfo,
    ) -> None:
        self.endpoint = require_loopback_endpoint(
            get_config_value(config, "script.generation.endpoint", _MISSING),
            "script.generation.endpoint",
        )
        self.model = _require_string(
            get_config_value(config, "script.generation.model", _MISSING),
            "script.generation.model",
        )
        self.timeout_sec = _require_positive_float(
            get_config_value(config, "script.generation.timeout_sec", 30),
            "script.generation.timeout_sec",
        )
        self.temperature = _require_temperature(
            get_config_value(config, "script.generation.temperature", 0.7)
        )
        self._urlopen = urlopen
        self._resolver = resolver
        self.last_raw_response: str | None = None

    def generate_text(
        self,
        prompt: str,
        *,
        purpose: str,
        config: object | None = None,
    ) -> str:
        prompt = require_prompt(prompt)
        purpose = require_purpose(purpose)
        self.last_raw_response = None

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
            },
            "metadata": {
                "purpose": purpose,
            },
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with self._open(request) as response:
                response_body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(response_body) > MAX_RESPONSE_BYTES:
                    self.last_raw_response = (
                        self._sanitize(response_body[:MAX_RESPONSE_BYTES].decode(
                            "utf-8",
                            errors="replace",
                        ))
                        + f"\n[truncated after {MAX_RESPONSE_BYTES} bytes]"
                    )
                    raise ValueError(
                        "HTTP text provider response exceeds "
                        f"{MAX_RESPONSE_BYTES} bytes"
                    )
                content_type = _response_header(response, "content-type")
                if content_type and not _is_json_content_type(content_type):
                    self.last_raw_response = self._sanitize(
                        response_body.decode("utf-8", errors="replace")
                    )
                    raise ValueError(
                        "HTTP text provider response Content-Type must be JSON"
                    )
        except urllib.error.HTTPError as exc:
            with exc:
                error_body = self._sanitize(_read_error_body(exc))
            self.last_raw_response = error_body or None
            detail = error_body.strip()[:500]
            message = f"HTTP text provider returned HTTP {exc.code}"
            if detail:
                message = f"{message}: {detail}"
            if exc.code >= 500 or exc.code in {408, 429}:
                raise ConnectionError(message) from exc
            raise ValueError(message) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise ConnectionError(
                f"HTTP text provider unavailable: {self.endpoint}"
            ) from exc

        self.last_raw_response = self._sanitize(
            response_body.decode("utf-8", errors="replace")
        )
        return _parse_response_text(self.last_raw_response.encode("utf-8"))

    def _open(self, request: urllib.request.Request) -> Any:
        return open_provider_request(
            request,
            timeout=self.timeout_sec,
            scope=EndpointScope.LOCAL_HTTP,
            resolver=self._resolver,
            urlopen=self._urlopen,
        )

    def _sanitize(self, value: str) -> str:
        return value


def _require_string(value: Any, field_name: str) -> str:
    if value is _MISSING or not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _require_positive_float(value: Any, field_name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a number") from exc
    if result <= 0:
        raise ValueError(f"{field_name} must be > 0")
    return result


def _require_temperature(value: Any) -> float:
    try:
        temperature = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("script.generation.temperature must be a number") from exc
    if not 0 <= temperature <= 2:
        raise ValueError("script.generation.temperature must be between 0 and 2")
    return temperature


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read(MAX_RESPONSE_BYTES + 1)
    except OSError:
        return ""
    if len(body) > MAX_RESPONSE_BYTES:
        return (
            body[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace")
            + f"\n[truncated after {MAX_RESPONSE_BYTES} bytes]"
        )
    return body.decode("utf-8", errors="replace")


def _response_header(response: Any, name: str) -> str | None:
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    value = headers.get(name) if hasattr(headers, "get") else None
    return str(value).strip() if value is not None else None


def _is_json_content_type(value: str) -> bool:
    media_type = value.partition(";")[0].strip().casefold()
    return media_type == "application/json" or media_type.endswith("+json")


def _parse_response_text(response_body: bytes) -> str:
    if not response_body:
        raise ValueError("HTTP text provider response is empty")

    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("HTTP text provider response is not valid JSON") from exc

    if isinstance(payload, str):
        return _require_response_text(payload)

    if not isinstance(payload, dict):
        raise ValueError("HTTP text provider response must be a JSON object")

    error_message = payload.get("error")
    if isinstance(error_message, str) and error_message.strip():
        raise RuntimeError(f"HTTP text provider returned error: {error_message.strip()}")

    for key in ("response", "text", "content"):
        value = payload.get(key)
        if isinstance(value, str):
            return _require_response_text(value)

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict) and isinstance(message.get("content"), str):
                return _require_response_text(message["content"])
            if isinstance(first.get("text"), str):
                return _require_response_text(first["text"])

    raise ValueError(
        "HTTP text provider response missing text field "
        "('response', 'text', 'content', or choices[0])"
    )


def _require_response_text(value: str) -> str:
    if not value.strip():
        raise ValueError("HTTP text provider response text is empty")
    return value
