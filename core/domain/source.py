"""Validate the metadata that identifies a project source."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlsplit

from exceptions.validation import ValidationError


SOURCE_SCHEMA_VERSION = 1
SOURCE_TYPES = frozenset({"paste", "text", "markdown", "pdf"})
SOURCE_TRUST_LEVELS = frozenset({"unknown", "low", "medium", "high"})
_SOURCE_ID_RE = re.compile(r"^source_[0-9a-f]{32}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    title: str
    source_type: str
    source_date: str | None
    author: str | None
    url: str | None
    notes: str | None
    trust: str
    enabled: bool
    checksum: str
    content_path: str
    original_filename: str | None
    imported_at: str
    char_count: int
    schema_version: int = SOURCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != SOURCE_SCHEMA_VERSION:
            raise ValidationError("unsupported source schema version")
        if not _SOURCE_ID_RE.fullmatch(self.source_id):
            raise ValidationError("source_id is invalid")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValidationError("source title must be a non-empty string")
        if self.source_type not in SOURCE_TYPES:
            raise ValidationError("source_type is invalid")
        if self.trust not in SOURCE_TRUST_LEVELS:
            raise ValidationError("source trust level is invalid")
        if not isinstance(self.enabled, bool):
            raise ValidationError("source enabled must be a boolean")
        if not _SHA256_RE.fullmatch(self.checksum):
            raise ValidationError("source checksum must be lowercase SHA-256")
        if self.content_path != f"content/{self.source_id}.txt":
            raise ValidationError("source content_path is invalid")
        if not isinstance(self.imported_at, str) or not self.imported_at:
            raise ValidationError("source imported_at must be a timestamp")
        if (
            isinstance(self.char_count, bool)
            or not isinstance(self.char_count, int)
            or self.char_count < 1
        ):
            raise ValidationError("source char_count must be a positive integer")
        _optional_text(self.author, "source author")
        _optional_text(self.notes, "source notes")
        _optional_text(self.original_filename, "source original_filename")
        _validate_date(self.source_date)
        _validate_url(self.url)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_id": self.source_id,
            "title": self.title,
            "source_type": self.source_type,
            "source_date": self.source_date,
            "author": self.author,
            "url": self.url,
            "notes": self.notes,
            "trust": self.trust,
            "enabled": self.enabled,
            "checksum": self.checksum,
            "content_path": self.content_path,
            "original_filename": self.original_filename,
            "imported_at": self.imported_at,
            "char_count": self.char_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SourceRecord":
        allowed = {
            "schema_version",
            "source_id",
            "title",
            "source_type",
            "source_date",
            "author",
            "url",
            "notes",
            "trust",
            "enabled",
            "checksum",
            "content_path",
            "original_filename",
            "imported_at",
            "char_count",
        }
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise ValidationError(
                "unknown source fields: " + ", ".join(unknown)
            )
        try:
            return cls(**data)
        except TypeError as exc:
            raise ValidationError(f"invalid source record: {exc}") from exc


def validate_source_metadata(
    *,
    title: Any,
    source_date: Any = None,
    author: Any = None,
    url: Any = None,
    notes: Any = None,
    trust: Any = "unknown",
    enabled: Any = True,
) -> dict[str, Any]:
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("source title must be a non-empty string")
    result = {
        "title": title.strip(),
        "source_date": _optional_text(source_date, "source date"),
        "author": _optional_text(author, "source author"),
        "url": _optional_text(url, "source URL"),
        "notes": _optional_text(notes, "source notes"),
        "trust": trust,
        "enabled": enabled,
    }
    _validate_date(result["source_date"])
    _validate_url(result["url"])
    if trust not in SOURCE_TRUST_LEVELS:
        raise ValidationError(
            "source trust must be one of: "
            + ", ".join(sorted(SOURCE_TRUST_LEVELS))
        )
    if not isinstance(enabled, bool):
        raise ValidationError("source enabled must be a boolean")
    return result


def _optional_text(value: Any, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{label} must be a string or null")
    stripped = value.strip()
    return stripped or None


def _validate_date(value: str | None) -> None:
    if value is None:
        return
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError("source date must use YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise ValidationError("source date must use YYYY-MM-DD")


def _validate_url(value: str | None) -> None:
    if value is None:
        return
    try:
        parsed = urlsplit(value)
        parsed_port = parsed.port
    except ValueError as exc:
        raise ValidationError("source URL must be a valid HTTP(S) URL") from exc
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValidationError("source URL must be a valid HTTP(S) URL")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValidationError(
            "source URL must not contain credentials or fragments"
        )
    if parsed_port is not None and not 1 <= parsed_port <= 65535:
        raise ValidationError("source URL contains an invalid port")
