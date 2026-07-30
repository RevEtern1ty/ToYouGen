from __future__ import annotations

import os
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
        prompt_revision_id: str | None = None,
        generation_run_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactRevision:
        revision_metadata = {"legacy_path": legacy_path}
        revision_metadata.update(metadata or {})
        generation_run_id = generation_run_id or _current_generation_run_id()
        return self.revision_service.create_revision(
            topic,
            artifact_ref,
            content,
            source=RevisionSource.GENERATED,
            prompt_revision_id=prompt_revision_id,
            generation_run_id=generation_run_id,
            provider=provider,
            model=model,
            status="generated",
            metadata=revision_metadata,
        )


def _current_generation_run_id() -> str | None:
    value = os.environ.get("TOYOUGEN_JOB_ID", "").strip()
    return value or None
