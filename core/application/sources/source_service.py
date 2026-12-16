"""Register and retrieve project sources for editorial review."""

from __future__ import annotations

import hashlib
import io
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from core.domain.source import SourceRecord, validate_source_metadata
from core.infrastructure.storage.paths import DATA_DIR
from core.infrastructure.storage.source_store import SourceStore
from exceptions.validation import ValidationError


MAX_SOURCE_BYTES = 10 * 1024 * 1024
MAX_SOURCE_CHARS = 2_000_000


class SourceService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        store: SourceStore | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.store = store or SourceStore(self.data_dir)

    def list_sources(self, topic_id: str) -> dict[str, Any]:
        return {
            "topic_id": topic_id,
            "sources": [
                self._summary(topic_id, item)
                for item in self.store.list(topic_id)
            ],
            "network_crawling_enabled": False,
        }

    def get_source(self, topic_id: str, source_id: str) -> dict[str, Any]:
        record = self.store.get(topic_id, source_id)
        return {
            **record.to_dict(),
            "content": self.store.content(topic_id, record),
            "network_crawling_enabled": False,
        }

    def add_paste(
        self,
        topic_id: str,
        *,
        content: Any,
        **metadata: Any,
    ) -> dict[str, Any]:
        if not isinstance(content, str):
            raise ValidationError("source content must be a string")
        normalized = _normalize_text(content)
        return self._add(
            topic_id,
            content=normalized,
            source_type="paste",
            original_filename=None,
            metadata=metadata,
        )

    def import_file(
        self,
        topic_id: str,
        *,
        filename: Any,
        content: bytes,
        **metadata: Any,
    ) -> dict[str, Any]:
        filename = _safe_filename(filename)
        if not isinstance(content, bytes):
            raise ValidationError("source file content must be bytes")
        if not content:
            raise ValidationError("source file is empty")
        if len(content) > MAX_SOURCE_BYTES:
            raise ValidationError(
                f"source file exceeds {MAX_SOURCE_BYTES} bytes"
            )
        suffix = Path(filename).suffix.lower()
        if suffix == ".txt":
            source_type = "text"
            text = _decode_utf8(content)
        elif suffix == ".md":
            source_type = "markdown"
            text = _decode_utf8(content)
        elif suffix == ".pdf":
            source_type = "pdf"
            text = _extract_pdf(content)
        else:
            raise ValidationError("source file must be .txt, .md, or .pdf")
        metadata.setdefault("title", Path(filename).stem)
        return self._add(
            topic_id,
            content=_normalize_text(text),
            source_type=source_type,
            original_filename=filename,
            metadata=metadata,
        )

    def update_source(
        self,
        topic_id: str,
        source_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        allowed = {
            "title",
            "source_date",
            "author",
            "url",
            "notes",
            "trust",
            "enabled",
        }
        unknown = sorted(set(updates) - allowed)
        if unknown:
            raise ValidationError(
                "unknown source update fields: " + ", ".join(unknown)
            )
        current = self.store.get(topic_id, source_id)
        values = {
            "title": current.title,
            "source_date": current.source_date,
            "author": current.author,
            "url": current.url,
            "notes": current.notes,
            "trust": current.trust,
            "enabled": current.enabled,
        }
        values.update(updates)
        validated = validate_source_metadata(**values)
        updated = replace(current, **validated)
        self.store.update(topic_id, updated)
        return self._summary(topic_id, updated)

    def _add(
        self,
        topic_id: str,
        *,
        content: str,
        source_type: str,
        original_filename: str | None,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        if len(content) > MAX_SOURCE_CHARS:
            raise ValidationError(
                f"source text exceeds {MAX_SOURCE_CHARS} characters"
            )
        validated = validate_source_metadata(**metadata)
        source_id = f"source_{uuid4().hex}"
        record = SourceRecord(
            source_id=source_id,
            source_type=source_type,
            checksum=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            content_path=f"content/{source_id}.txt",
            original_filename=original_filename,
            imported_at=_timestamp(),
            char_count=len(content),
            **validated,
        )
        self.store.save_new(topic_id, record, content)
        return self._summary(topic_id, record)

    def _summary(
        self,
        topic_id: str,
        record: SourceRecord,
    ) -> dict[str, Any]:
        content = self.store.content(topic_id, record)
        preview = " ".join(content.split())
        return {
            **record.to_dict(),
            "content_preview": (
                preview if len(preview) <= 240 else preview[:237].rstrip() + "..."
            ),
        }


def _normalize_text(value: str) -> str:
    normalized = value.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    normalized = "\n".join(line.rstrip() for line in normalized.splitlines()).strip()
    if not normalized:
        raise ValidationError("source text must not be empty")
    return normalized + "\n"


def _decode_utf8(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError("source text file must use UTF-8") from exc


def _extract_pdf(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValidationError(
            "PDF source import requires the optional pypdf dependency"
        ) from exc
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [str(page.extract_text() or "").strip() for page in reader.pages]
    except Exception as exc:
        raise ValidationError(f"PDF source could not be read: {exc}") from exc
    text = "\n\n".join(page for page in pages if page)
    if not text.strip():
        raise ValidationError("PDF source does not contain extractable text")
    return text


def _safe_filename(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("source filename must be a non-empty string")
    name = Path(value.strip()).name
    if name != value.strip() or name in {".", ".."}:
        raise ValidationError("source filename must not contain a path")
    return name


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
