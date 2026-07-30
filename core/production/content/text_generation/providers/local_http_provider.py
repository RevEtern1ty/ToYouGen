from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any

from core.domain.config.url_validation import require_http_endpoint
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

    def __init__(self, config: object | None = None) -> None:
        self.endpoint = require_http_endpoint(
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
        self.last_raw_response: str | None = None
        self.last_request_metadata: dict[str, Any] = {}
        self.last_response_metadata: dict[str, Any] = {}
        self.last_usage_metadata: dict[str, Any] = {}
        self.last_cost_metadata: dict[str, Any] = {}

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
        self.last_response_metadata = {}
        self.last_usage_metadata = {}
        self.last_cost_metadata = {}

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
        self.last_request_metadata = {
            "endpoint": self.endpoint,
            "model": self.model,
            "timeout_sec": self.timeout_sec,
            "stream": False,
            "options": {
                "temperature": self.temperature,
            },
            "metadata": {
                "purpose": purpose,
            },
            "prompt_chars": len(prompt),
            "prompt_bytes": len(prompt.encode("utf-8")),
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
            with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                response_body = response.read(MAX_RESPONSE_BYTES + 1)
                self.last_response_metadata = _response_metadata(
                    response,
                    response_body,
                )
                if len(response_body) > MAX_RESPONSE_BYTES:
                    self.last_raw_response = (
                        response_body[:MAX_RESPONSE_BYTES].decode(
                            "utf-8",
                            errors="replace",
                        )
                        + f"\n[truncated after {MAX_RESPONSE_BYTES} bytes]"
                    )
                    raise ValueError(
                        "Local HTTP text provider response exceeds "
                        f"{MAX_RESPONSE_BYTES} bytes"
                    )
        except urllib.error.HTTPError as exc:
            error_body = _read_error_body(exc)
            self.last_raw_response = error_body or None
            self.last_response_metadata = {
                "status_code": exc.code,
                "error_type": "http_error",
                "response_bytes": len(error_body.encode("utf-8")) if error_body else 0,
            }
            detail = error_body.strip()[:500]
            message = f"Local HTTP text provider returned HTTP {exc.code}"
            if detail:
                message = f"{message}: {detail}"
            if exc.code >= 500 or exc.code in {408, 429}:
                raise ConnectionError(message) from exc
            raise ValueError(message) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise ConnectionError(
                f"Local HTTP text provider unavailable: {self.endpoint}"
            ) from exc

        self.last_raw_response = response_body.decode("utf-8", errors="replace")
        self.last_usage_metadata = _usage_metadata(response_body)
        return _parse_response_text(response_body)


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
        body = exc.read()
    except OSError:
        return ""
    return body.decode("utf-8", errors="replace")


def _parse_response_text(response_body: bytes) -> str:
    if not response_body:
        raise ValueError("Local HTTP text provider response is empty")

    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Local HTTP text provider response is not valid JSON") from exc

    if isinstance(payload, str):
        return _require_response_text(payload)

    if not isinstance(payload, dict):
        raise ValueError("Local HTTP text provider response must be a JSON object")

    error_message = payload.get("error")
    if isinstance(error_message, str) and error_message.strip():
        raise RuntimeError(f"Local HTTP text provider returned error: {error_message.strip()}")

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
        "Local HTTP text provider response missing text field "
        "('response', 'text', 'content', or choices[0])"
    )


def _response_metadata(response, response_body: bytes) -> dict[str, Any]:
    metadata: dict[str, Any] = {
        "response_bytes": len(response_body),
    }
    status_code = getattr(response, "status", None) or getattr(response, "code", None)
    if status_code is not None:
        metadata["status_code"] = status_code
    headers = getattr(response, "headers", None)
    content_type = _header_value(headers, "Content-Type")
    if content_type:
        metadata["content_type"] = content_type
    return metadata


def _header_value(headers, name: str) -> str:
    if headers is None:
        return ""
    getter = getattr(headers, "get", None)
    if callable(getter):
        value = getter(name)
        return value if isinstance(value, str) else ""
    return ""


def _usage_metadata(response_body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}

    usage = payload.get("usage")
    if isinstance(usage, dict):
        return _copy_numeric_fields(
            usage,
            {
                "prompt_tokens": "prompt_tokens",
                "completion_tokens": "completion_tokens",
                "total_tokens": "total_tokens",
            },
        )

    result = _copy_numeric_fields(
        payload,
        {
            "prompt_eval_count": "prompt_tokens",
            "eval_count": "completion_tokens",
            "prompt_eval_duration": "prompt_eval_duration_ns",
            "eval_duration": "completion_duration_ns",
            "total_duration": "total_duration_ns",
        },
    )
    if "prompt_tokens" in result and "completion_tokens" in result:
        result["total_tokens"] = result["prompt_tokens"] + result["completion_tokens"]
    return result


def _copy_numeric_fields(
    payload: dict[str, Any],
    mapping: dict[str, str],
) -> dict[str, int | float]:
    result: dict[str, int | float] = {}
    for source, target in mapping.items():
        value = payload.get(source)
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            result[target] = value
    return result


def _require_response_text(value: str) -> str:
    if not value.strip():
        raise ValueError("Local HTTP text provider response text is empty")
    return value
