from __future__ import annotations

from pathlib import Path

from core.domain.artifacts.draft import DRAFT_CURRENT_ID, ArtifactDraft
from core.domain.artifacts.revision import ArtifactRef
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.io import read_json


class DraftStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_current_draft(self, topic: str, draft: ArtifactDraft) -> Path:
        if draft.draft_id != DRAFT_CURRENT_ID:
            raise ValueError(f"current draft id must be {DRAFT_CURRENT_ID}")
        path = self.current_draft_path(topic, draft.artifact_ref)
        return atomic_write_json(path, draft.to_dict())

    def load_current_draft(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactDraft:
        return ArtifactDraft.from_dict(read_json(self.current_draft_path(topic, artifact_ref)))

    def current_draft_path(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return self.drafts_root(topic, artifact_ref) / "current.json"

    def drafts_root(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return artifact_paths.artifact_root(self.output_dir, topic, artifact_ref) / "drafts"
