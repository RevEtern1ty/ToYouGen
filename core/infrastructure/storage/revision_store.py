from __future__ import annotations

from pathlib import Path

from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


class RevisionStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_revision(self, topic: str, revision: ArtifactRevision) -> Path:
        artifact_paths.validate_storage_id(revision.revision_id, "revision_id")
        path = self.revision_path(topic, revision.artifact_ref, revision.revision_id)
        if path.exists():
            raise FileExistsError(f"Revision already exists: {revision.revision_id}")
        return atomic_write_json(path, revision.to_dict())

    def load_revision(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> ArtifactRevision:
        path = self.revision_path(topic, artifact_ref, revision_id)
        return ArtifactRevision.from_dict(read_json(path))

    def list_revisions(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> list[ArtifactRevision]:
        root = self.revisions_root(topic, artifact_ref)
        if not root.exists():
            return []
        if not root.is_dir():
            raise ValidationError(f"Revision root is not a directory: {root}")

        revisions: list[ArtifactRevision] = []
        for path in sorted(root.glob("*/artifact.json")):
            revisions.append(ArtifactRevision.from_dict(read_json(path)))
        return revisions

    def revision_path(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> Path:
        artifact_paths.validate_storage_id(revision_id, "revision_id")
        return self.revisions_root(topic, artifact_ref) / revision_id / "artifact.json"

    def revisions_root(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return artifact_paths.artifact_root(self.output_dir, topic, artifact_ref) / "revisions"
