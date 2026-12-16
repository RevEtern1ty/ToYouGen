"""Store the event history behind generated and edited artifacts."""

from __future__ import annotations

from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.provenance import ProvenanceEvent
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json


class ProvenanceStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_event(self, event: ProvenanceEvent) -> Path:
        artifact_paths.validate_storage_id(event.event_id, "event_id")
        path = self.event_path(event.topic, event.event_id)
        if path.exists():
            raise FileExistsError(f"Provenance event already exists: {event.event_id}")
        return atomic_write_json(path, event.to_dict())

    def list_events(self, topic: str) -> list[ProvenanceEvent]:
        root = self.events_root(topic)
        if not root.exists():
            return []
        events = [
            ProvenanceEvent.from_dict(read_json(path))
            for path in sorted(root.glob("*.json"))
        ]
        return sorted(events, key=lambda event: event.timestamp)

    def event_path(self, topic: str, event_id: str) -> Path:
        artifact_paths.validate_storage_id(event_id, "event_id")
        return self.events_root(topic) / f"{event_id}.json"

    def events_root(self, topic: str) -> Path:
        topic_id = validate_topic_id(topic)
        topic_root = ensure_within_root(self.output_dir / topic_id, self.output_dir)
        text_factory_root = ensure_within_root(
            topic_root / artifact_paths.TEXT_FACTORY_DIR_NAME,
            topic_root,
        )
        return ensure_within_root(text_factory_root / "provenance", text_factory_root)
