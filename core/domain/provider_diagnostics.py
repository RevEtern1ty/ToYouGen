from __future__ import annotations

from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


REDACTED = "[REDACTED]"

_SECRET_KEYS = {
    "access_token",
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "cookie",
    "id_token",
    "password",
    "refresh_token",
    "secret",
    "token",
}
_SECRET_KEY_SUFFIXES = (
    "_api_key",
    "_apikey",
    "_authorization",
    "_bearer",
    "_cookie",
    "_password",
    "_secret",
    "_secret_key",
    "_token",
)
_CONTENT_KEYS = {
    "body",
    "content",
    "messages",
    "prompt",
    "raw_response",
    "response",
    "response_text",
}


def redact_metadata(value: Any, *, field_name: str | None = None) -> Any:
    if field_name is not None and _is_sensitive_key(field_name):
        return REDACTED
    if isinstance(value, dict):
        return {
            str(key): redact_metadata(child, field_name=str(key))
            for key, child in value.items()
        }
    if isinstance(value, list):
        return [redact_metadata(item) for item in value]
    if isinstance(value, tuple):
        return [redact_metadata(item) for item in value]
    if isinstance(value, str):
        return _redact_url(value)
    return value


def normalize_provider_diagnostic(metadata: dict[str, Any]) -> dict[str, Any]:
    data = dict(metadata)
    provider = data.get("provider")
    model = data.get("model")
    purpose = data.get("purpose")
    request_id = data.get("request_id") or _short_hash(data.get("prompt_sha256"))
    response_id = data.get("response_id") or _short_hash(
        data.get("raw_response_sha256")
    )
    data["request_id"] = request_id
    data["response_id"] = response_id

    request = data.get("request")
    if not isinstance(request, dict):
        request = {
            "provider": provider,
            "model": model,
            "purpose": purpose,
            "request_id": request_id,
            "prompt_path": data.get("prompt_path"),
            "prompt_sha256": data.get("prompt_sha256"),
            "content_redacted": True,
            "metadata": {},
        }
    else:
        request = dict(request)
        request.setdefault("request_id", request_id)

    response = data.get("response")
    if not isinstance(response, dict):
        response = {
            "response_id": response_id,
            "raw_response_path": data.get("raw_response_path"),
            "raw_response_sha256": data.get("raw_response_sha256"),
            "content_redacted": True,
            "metadata": {},
        }
    else:
        response = dict(response)
        response.setdefault("response_id", response_id)

    timing = data.get("timing")
    if not isinstance(timing, dict):
        timing = {"duration_ms": data.get("duration_ms")}

    usage = data.get("usage")
    if not isinstance(usage, dict):
        usage = {}

    cost = data.get("cost")
    if not isinstance(cost, dict):
        cost = {
            "estimated_usd": None,
            "currency": "USD",
            "source": "not_configured",
        }

    data["request"] = request
    data["response"] = response
    data["timing"] = timing
    data["usage"] = usage
    data["cost"] = cost
    return data


def _short_hash(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    return value[:24]


def _is_sensitive_key(key: str) -> bool:
    normalized = key.strip().lower().replace("-", "_")
    if normalized in _CONTENT_KEYS:
        return True
    return normalized in _SECRET_KEYS or normalized.endswith(_SECRET_KEY_SUFFIXES)


def _redact_url(value: str) -> str:
    try:
        parsed = urlsplit(value)
    except ValueError:
        return value

    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return value

    netloc = parsed.netloc
    if parsed.username or parsed.password:
        host = parsed.hostname or ""
        if parsed.port:
            host = f"{host}:{parsed.port}"
        netloc = host

    if not parsed.query:
        return urlunsplit(
            (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
        )

    query = []
    changed = False
    for key, item_value in parse_qsl(parsed.query, keep_blank_values=True):
        if _is_sensitive_key(key):
            query.append((key, REDACTED))
            changed = True
        else:
            query.append((key, item_value))

    if not changed:
        return urlunsplit(
            (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
        )

    return urlunsplit(
        (parsed.scheme, netloc, parsed.path, urlencode(query), parsed.fragment)
    )
