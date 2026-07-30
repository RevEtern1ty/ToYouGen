from __future__ import annotations

from pathlib import Path
from typing import Any

from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision, RevisionSource
from core.infrastructure.storage.revision_store import RevisionStore


class GeneratedArtifactRecorder:
    def __init__(
        self,
        output_dir: Path,
        revision_store: RevisionStore | None = None,
    ) -> None:
        self.revision_store = revision_store or RevisionStore(output_dir)
        self.revision_service = ArtifactRevisionService(self.revision_store)

    def record_generated(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        content: Any,
        *,
        legacy_path: str,
        provider: str | None = None,
        model: str | None = None,
    ) -> ArtifactRevision:
        return self.revision_service.create_revision(
            topic,
            artifact_ref,
            content,
            source=RevisionSource.GENERATED,
            provider=provider,
            model=model,
            status="generated",
            metadata={"legacy_path": legacy_path},
        )
