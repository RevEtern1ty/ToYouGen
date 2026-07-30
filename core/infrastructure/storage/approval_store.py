from __future__ import annotations

from pathlib import Path

from core.domain.artifacts.approval import ApprovalPointer
from core.domain.artifacts.revision import ArtifactRef
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.production.content.text_generation.io import read_json


class ApprovalStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_approval(self, topic: str, approval: ApprovalPointer) -> Path:
        artifact_paths.validate_storage_id(
            approval.approved_target_id,
            "approved_target_id",
        )
        path = self.approval_path(topic, approval.artifact_ref)
        return atomic_write_json(path, approval.to_dict())

    def load_approval(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ApprovalPointer:
        return ApprovalPointer.from_dict(read_json(self.approval_path(topic, artifact_ref)))

    def approval_path(self, topic: str, artifact_ref: ArtifactRef) -> Path:
        return artifact_paths.artifact_root(self.output_dir, topic, artifact_ref) / "approved.json"
