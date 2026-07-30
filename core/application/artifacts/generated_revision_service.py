from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.application.artifacts.revision_service import ArtifactRevisionService
from core.domain.artifacts.approval import ApprovalPointer, ApprovalTargetKind
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision, RevisionSource
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.revision_store import RevisionStore


class GeneratedArtifactRecorder:
    def __init__(
        self,
        output_dir: Path,
        revision_store: RevisionStore | None = None,
        approval_store: ApprovalStore | None = None,
    ) -> None:
        self.revision_store = revision_store or RevisionStore(output_dir)
        self.approval_store = approval_store or ApprovalStore(output_dir)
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
        revision = self.revision_service.create_revision(
            topic,
            artifact_ref,
            content,
            source=RevisionSource.GENERATED,
            provider=provider,
            model=model,
            status="generated",
            metadata={"legacy_path": legacy_path},
        )

        approval_path = self.approval_store.approval_path(topic, artifact_ref)
        if not approval_path.exists():
            approval = ApprovalPointer(
                artifact_ref=artifact_ref,
                approved_target_kind=ApprovalTargetKind.REVISION,
                approved_target_id=revision.revision_id,
                approved_at=_format_timestamp(_utc_now()),
                approved_by="generation",
                comment="Initial generated artifact approval",
            )
            self.approval_store.save_approval(topic, approval)

        return revision


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )
