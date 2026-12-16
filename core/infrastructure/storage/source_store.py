"""Persist source records and the evidence files they reference."""

from __future__ import annotations

import json
from pathlib import Path

from core.application.topic.validation import resolve_topic_path
from core.domain.source import SOURCE_SCHEMA_VERSION, SourceRecord
from core.infrastructure.storage.atomic import atomic_publish_files, atomic_write_json
from core.infrastructure.storage.paths import DATA_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


class SourceStore:
    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR

    def list(self, topic_id: str) -> list[SourceRecord]:
        index_path = self._index_path(topic_id)
        if not index_path.is_file():
            return []
        try:
            payload = read_json(index_path)
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValidationError(f"invalid source index: {exc}") from exc
        if set(payload) != {"schema_version", "sources"}:
            raise ValidationError("invalid source index fields")
        if payload.get("schema_version") != SOURCE_SCHEMA_VERSION:
            raise ValidationError("unsupported source index schema version")
        sources = payload.get("sources")
        if not isinstance(sources, list) or not all(
            isinstance(item, dict) for item in sources
        ):
            raise ValidationError("source index sources must be a list")
        records = [SourceRecord.from_dict(item) for item in sources]
        identifiers = [record.source_id for record in records]
        if len(identifiers) != len(set(identifiers)):
            raise ValidationError("source index contains duplicate IDs")
        return sorted(records, key=lambda item: (item.title.lower(), item.source_id))

    def get(self, topic_id: str, source_id: str) -> SourceRecord:
        for record in self.list(topic_id):
            if record.source_id == source_id:
                return record
        raise ValidationError(f"source not found: {source_id}")

    def content(self, topic_id: str, record: SourceRecord) -> str:
        path = self._source_root(topic_id) / record.content_path
        path = ensure_within_root(path, self._source_root(topic_id))
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValidationError(
                f"source content is unavailable: {record.source_id}"
            ) from exc
        if not text.strip():
            raise ValidationError(
                f"source content is empty: {record.source_id}"
            )
        return text

    def save_new(
        self,
        topic_id: str,
        record: SourceRecord,
        content: str,
    ) -> None:
        records = self.list(topic_id)
        if any(item.source_id == record.source_id for item in records):
            raise ValidationError(f"source already exists: {record.source_id}")
        if any(item.checksum == record.checksum for item in records):
            duplicate = next(
                item for item in records if item.checksum == record.checksum
            )
            raise ValidationError(
                f"duplicate source content: {duplicate.source_id}"
            )
        root = self._source_root(topic_id)
        content_path = ensure_within_root(root / record.content_path, root)
        index_path = self._index_path(topic_id)
        index_payload = self._index_payload([*records, record])
        atomic_publish_files(
            {
                content_path: lambda path: path.write_text(
                    content,
                    encoding="utf-8",
                ),
                index_path: lambda path: path.write_text(
                    json.dumps(index_payload, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                ),
            }
        )

    def update(self, topic_id: str, updated: SourceRecord) -> None:
        records = self.list(topic_id)
        found = False
        result = []
        for record in records:
            if record.source_id == updated.source_id:
                found = True
                result.append(updated)
            else:
                result.append(record)
        if not found:
            raise ValidationError(f"source not found: {updated.source_id}")
        self._save_index(topic_id, result)

    def _save_index(
        self,
        topic_id: str,
        records: list[SourceRecord],
    ) -> None:
        path = self._index_path(topic_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(
            path,
            self._index_payload(records),
        )

    @staticmethod
    def _index_payload(records: list[SourceRecord]) -> dict:
        return {
            "schema_version": SOURCE_SCHEMA_VERSION,
            "sources": [
                record.to_dict()
                for record in sorted(
                    records,
                    key=lambda item: (item.title.lower(), item.source_id),
                )
            ],
        }

    def _source_root(self, topic_id: str) -> Path:
        topic_root = resolve_topic_path(self.data_dir, topic_id)
        if not topic_root.is_dir():
            raise ValidationError(f"Topic folder not found: {topic_root}")
        return ensure_within_root(topic_root / "sources", topic_root)

    def _index_path(self, topic_id: str) -> Path:
        return self._source_root(topic_id) / "index.json"
