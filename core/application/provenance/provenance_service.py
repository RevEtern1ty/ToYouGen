"""Append provenance events and trace their relationships across revisions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.domain.artifacts.revision import ArtifactRef
from core.domain.provenance import ProvenanceEvent
from core.infrastructure.storage.provenance_store import ProvenanceStore


class ProvenanceService:
    def __init__(
        self,
        store: ProvenanceStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.store = store or ProvenanceStore()
        self.clock = clock or _utc_now
        self.id_factory = id_factory

    def record(
        self,
        *,
        topic: str,
        artifact_ref: ArtifactRef,
        event_type: str,
        actor: str = "system",
        from_id: str | None = None,
        to_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ProvenanceEvent:
        event = ProvenanceEvent(
            event_id=self.id_factory() if self.id_factory else _new_event_id(),
            event_type=event_type,
            topic=topic,
            artifact_ref=artifact_ref,
            actor=actor,
            timestamp=_format_timestamp(self.clock()),
            from_id=from_id,
            to_id=to_id,
            metadata=metadata or {},
        )
        self.store.save_event(event)
        return event

    def list_events(self, topic: str) -> list[ProvenanceEvent]:
        return self.store.list_events(topic)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )


def _new_event_id() -> str:
    return f"evt_{uuid4().hex}"
