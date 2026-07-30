from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.application.provenance import ProvenanceService
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.provenance_store import ProvenanceStore
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class MaterializationResult:
    topic: str
    artifact_ref: ArtifactRef
    revision_id: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "artifact_ref": self.artifact_ref.to_dict(),
            "revision_id": self.revision_id,
            "path": self.path,
        }


class ArtifactMaterializationService:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.resolver = ArtifactResolutionService(self.output_dir)
        self.provenance = ProvenanceService(ProvenanceStore(self.output_dir))

    def materialize(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> MaterializationResult:
        resolved = self.resolver.resolve(
            topic,
            artifact_ref,
            require_approval=True,
        )
        if resolved.target_kind != "revision":
            raise ValidationError("Only an approved immutable revision can be materialized")

        topic_root = ensure_within_root(self.output_dir / topic, self.output_dir)
        topic_root.mkdir(parents=True, exist_ok=True)
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            path = atomic_write_text(
                topic_root / "script.txt",
                str(resolved.content).rstrip() + "\n",
            )
        elif artifact_ref.kind == ArtifactKind.SCENE_SCRIPT:
            path = self._materialize_scene_script(
                topic_root,
                artifact_ref,
                resolved.content,
            )
        else:
            filename = {
                ArtifactKind.OUTLINE: "outline.json",
                ArtifactKind.SCENES: "scenes.json",
            }[artifact_ref.kind]
            path = atomic_write_json(topic_root / filename, resolved.content)

        self.provenance.record(
            topic=topic,
            artifact_ref=artifact_ref,
            event_type="artifact_materialized",
            actor="user",
            to_id=resolved.target_id,
            metadata={
                "path": str(path),
                "content_sha256": resolved.content_sha256,
            },
        )
        return MaterializationResult(
            topic=topic,
            artifact_ref=artifact_ref,
            revision_id=resolved.target_id,
            path=str(path),
        )

    @staticmethod
    def _materialize_scene_script(
        topic_root: Path,
        artifact_ref: ArtifactRef,
        content: Any,
    ) -> Path:
        path = topic_root / "scene_scripts.json"
        payload: dict[str, Any] = {"scenes": []}
        if path.is_file():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("scenes"), list):
                payload = loaded
        scenes = [
            scene
            for scene in payload["scenes"]
            if not (
                isinstance(scene, dict)
                and scene.get("id") == artifact_ref.item_id
            )
        ]
        scenes.append(content)
        scenes.sort(
            key=lambda scene: (
                scene.get("order", 0) if isinstance(scene, dict) else 0,
                scene.get("id", "") if isinstance(scene, dict) else "",
            )
        )
        payload["scenes"] = scenes
        return atomic_write_json(path, payload)
