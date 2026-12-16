"""Parse structured provider output and reject malformed JSON."""

from __future__ import annotations

import json
from json import JSONDecodeError
from typing import Any

_PREVIEW_LIMIT = 300
_PARSE_FAILED = object()


def parse_json_response(text: str) -> dict | list:
    data = _parse_direct_or_fenced(text)
    if isinstance(data, (dict, list)):
        return data
    if data is not _PARSE_FAILED:
        raise _type_error("JSON object or array", text)

    cleaned = _strip_markdown_fence(_validate_text(text))
    object_index = cleaned.find("{")
    array_index = cleaned.find("[")

    if object_index == -1 and array_index == -1:
        raise _parse_error("Could not find JSON object or array in response", text)

    if array_index != -1 and (object_index == -1 or array_index < object_index):
        return extract_json_array(cleaned)
    return extract_json_object(cleaned)


def extract_json_object(text: str) -> dict:
    data = _parse_direct_or_fenced(text)
    if isinstance(data, dict):
        return data
    if data is not _PARSE_FAILED:
        raise _type_error("JSON object", text)

    candidate = _extract_between(text, "{", "}", "JSON object")
    return _parse_expected(candidate, dict, "JSON object", text)


def extract_json_array(text: str) -> list:
    data = _parse_direct_or_fenced(text)
    if isinstance(data, list):
        return data
    if data is not _PARSE_FAILED:
        raise _type_error("JSON array", text)

    candidate = _extract_between(text, "[", "]", "JSON array")
    return _parse_expected(candidate, list, "JSON array", text)


def _parse_direct_or_fenced(text: str) -> Any:
    raw_text = _validate_text(text)

    try:
        return json.loads(raw_text)
    except JSONDecodeError:
        pass

    fenced_text = _strip_markdown_fence(raw_text)
    if fenced_text != raw_text:
        try:
            return json.loads(fenced_text)
        except JSONDecodeError:
            pass

    return _PARSE_FAILED


def _parse_expected(
    candidate: str,
    expected_type: type,
    expected_label: str,
    original_text: str,
) -> Any:
    try:
        data = json.loads(candidate)
    except JSONDecodeError as exc:
        raise _parse_error(f"Could not parse extracted {expected_label}", original_text, exc) from exc

    if not isinstance(data, expected_type):
        raise _type_error(expected_label, original_text)
    return data


def _extract_between(text: str, start_token: str, end_token: str, label: str) -> str:
    cleaned = _strip_markdown_fence(_validate_text(text))
    start = cleaned.find(start_token)
    end = cleaned.rfind(end_token)

    if start == -1 or end == -1 or start >= end:
        raise _parse_error(f"Could not find {label} in response", text)

    return cleaned[start : end + 1]


def _strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```") or not stripped.endswith("```"):
        return stripped

    lines = stripped.splitlines()
    if len(lines) < 2:
        return stripped

    opening = lines[0].strip()
    closing = lines[-1].strip()
    if not opening.startswith("```") or closing != "```":
        return stripped

    return "\n".join(lines[1:-1]).strip()


def _validate_text(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError(f"JSON response must be text. Preview: {_preview(text)}")
    if not text.strip():
        raise ValueError(f"JSON response is empty. Preview: {_preview(text)}")
    return text


def _parse_error(message: str, text: str, exc: JSONDecodeError | None = None) -> ValueError:
    suffix = f": {exc.msg}" if exc else ""
    return ValueError(f"{message}{suffix}. Preview: {_preview(text)}")


def _type_error(expected_label: str, text: str) -> ValueError:
    return ValueError(f"Expected {expected_label}. Preview: {_preview(text)}")


def _preview(text: object) -> str:
    if text is None:
        return "<None>"

    preview = str(text).strip().replace("\r", " ").replace("\n", " ")
    if not preview:
        return "<empty>"

    if len(preview) > _PREVIEW_LIMIT:
        return preview[: _PREVIEW_LIMIT - 3] + "..."
    return preview
