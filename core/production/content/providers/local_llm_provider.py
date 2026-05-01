from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Any

from core.production.content.providers.base import TextProvider


_MISSING = object()


class LocalLLMProvider(TextProvider):
    def __init__(self, config: Any, timeout_sec: float = 30.0) -> None:
        text_config = _resolve_text_config(config)

        self.endpoint = _require_string(
            _config_value(text_config, "endpoint", "local_endpoint"),
            "text.local_endpoint",
        )
        self.model = _require_string(
            _config_value(text_config, "model", "local_model"),
            "text.local_model",
        )
        self.temperature = _require_temperature(
            _config_value(text_config, "temperature"),
        )
        self.max_tokens = _require_max_tokens(
            _config_value(text_config, "max_tokens"),
        )
        self.timeout_sec = timeout_sec

    def generate(self, prompt: str) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be a non-empty string")

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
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
            with urllib.request.urlopen(request, timeout=self.timeout_sec) as response:
                response_body = response.read()
        except urllib.error.HTTPError as exc:
            detail = _read_error_detail(exc)
            message = f"Local LLM endpoint returned HTTP {exc.code}"
            if detail:
                message = f"{message}: {detail}"
            raise ConnectionError(message) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            raise ConnectionError(
                f"Local LLM endpoint unavailable: {self.endpoint}"
            ) from exc

        return _parse_ollama_response(response_body)


def _resolve_text_config(config: Any) -> Any:
    text_config = _config_value(config, "text")
    if text_config is not _MISSING:
        return text_config
    return config


def _config_value(config: Any, *names: str) -> Any:
    for name in names:
        if isinstance(config, dict) and name in config:
            return config[name]
        if hasattr(config, name):
            return getattr(config, name)
    return _MISSING


def _require_string(value: Any, field_name: str) -> str:
    if value is _MISSING or not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _require_temperature(value: Any) -> float:
    if value is _MISSING:
        raise ValueError("text.temperature is required")
    try:
        temperature = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("text.temperature must be a number") from exc
    if not 0 <= temperature <= 2:
        raise ValueError("text.temperature must be between 0 and 2")
    return temperature


def _require_max_tokens(value: Any) -> int:
    if value is _MISSING:
        raise ValueError("text.max_tokens is required")
    try:
        max_tokens = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("text.max_tokens must be an integer") from exc
    if max_tokens <= 0:
        raise ValueError("text.max_tokens must be > 0")
    return max_tokens


def _read_error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        body = exc.read()
    except OSError:
        return ""
    detail = body.decode("utf-8", errors="replace").strip()
    return detail[:500]


def _parse_ollama_response(response_body: bytes) -> str:
    if not response_body:
        raise ValueError("Local LLM response is empty")

    try:
        payload = json.loads(response_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Local LLM response is not valid JSON") from exc

    if not isinstance(payload, dict):
        raise ValueError("Local LLM response must be a JSON object")

    error_message = payload.get("error")
    if isinstance(error_message, str) and error_message.strip():
        raise RuntimeError(f"Local LLM returned error: {error_message.strip()}")

    text = payload.get("response")
    if not isinstance(text, str):
        raise ValueError("Local LLM response missing string 'response' field")
    if not text.strip():
        raise ValueError("Local LLM response text is empty")

    return text
