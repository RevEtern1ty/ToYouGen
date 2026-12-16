"""Record generated content with its input revisions and generation run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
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
        generation_run_id: str | None = None,
        prompt_revision_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ArtifactRevision:
        revision_metadata = dict(metadata or {})
        revision_metadata["legacy_path"] = legacy_path
        revision = self.revision_service.create_generated_revision(
            topic,
            artifact_ref,
            content,
            generation_run_id=generation_run_id,
            prompt_revision_id=prompt_revision_id,
            provider=provider,
            model=model,
            metadata=revision_metadata,
        )
        ArtifactDraftService(
            DraftStore(self.revision_store.output_dir),
            self.revision_store,
            approval_store=ApprovalStore(self.revision_store.output_dir),
        ).refresh_stale_state(topic, artifact_ref)
        return revision
