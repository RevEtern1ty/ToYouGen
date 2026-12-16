"""Create immutable artifact revisions and link them to their predecessors."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from core.domain.artifacts.revision import (
    ArtifactRef,
    ArtifactRevision,
    ArtifactSource,
    ArtifactStatus,
    calculate_content_sha256,
)
from core.infrastructure.storage.revision_store import RevisionStore


class ArtifactRevisionService:
    def __init__(
        self,
        revision_store: RevisionStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.revision_store = revision_store or RevisionStore()
        self.clock = clock or _utc_now
        self.id_factory = id_factory

    def create_generated_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        content: Any,
        *,
        parent_revision_id: str | None = None,
        prompt_revision_id: str | None = None,
        generation_run_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactRevision:
        if parent_revision_id is None:
            revisions = self.list_revisions(topic, artifact_ref)
            if revisions:
                parent_revision_id = revisions[-1].revision_id
        return self.create_revision(
            topic,
            artifact_ref,
            content,
            source=ArtifactSource.GENERATED,
            parent_revision_id=parent_revision_id,
            prompt_revision_id=prompt_revision_id,
            generation_run_id=generation_run_id,
            provider=provider,
            model=model,
            status=ArtifactStatus.GENERATED,
            metadata=metadata,
        )

    def create_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        content: Any,
        *,
        source: ArtifactSource = ArtifactSource.GENERATED,
        parent_revision_id: str | None = None,
        prompt_revision_id: str | None = None,
        generation_run_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        status: ArtifactStatus = ArtifactStatus.CREATED,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactRevision:
        if parent_revision_id is not None:
            self.revision_store.load_revision(
                topic,
                artifact_ref,
                parent_revision_id,
            )
        created_at = _format_timestamp(self.clock())
        revision = ArtifactRevision(
            revision_id=(
                self.id_factory() if self.id_factory else _new_revision_id(created_at)
            ),
            topic_id=topic,
            artifact_ref=artifact_ref,
            source=source,
            parent_revision_id=parent_revision_id,
            created_at=created_at,
            content_sha256=calculate_content_sha256(content),
            prompt_revision_id=prompt_revision_id,
            generation_run_id=generation_run_id,
            provider=provider,
            model=model,
            status=status,
            metadata=metadata or {},
            content=content,
        )
        self.revision_store.save_revision(topic, revision)
        return revision

    def list_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRevision]:
        return self.revision_store.list_revisions(topic, artifact_ref)

    def get_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ArtifactRevision:
        return self.revision_store.load_revision(topic, artifact_ref, revision_id)

    load_revision = get_revision


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _new_revision_id(created_at: str) -> str:
    timestamp = (
        created_at.replace("-", "")
        .replace(":", "")
        .replace(".", "")
        .replace("+", "")
    )
    return f"rev_{timestamp}_{uuid4().hex[:8]}"
