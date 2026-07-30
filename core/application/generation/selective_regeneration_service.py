from __future__ import annotations

from pathlib import Path

from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, ArtifactRevision
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.revision_store import RevisionStore
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.production.content.generate_outline import _read_facts_text
from core.production.content.text_generation import (
    StructuredTextGenerationService,
    load_selected_outline,
    load_selected_scene_plan,
)
from exceptions.validation import ValidationError


class SelectiveRegenerationService:
    def __init__(
        self,
        output_dir: Path | None = None,
        data_dir: Path | None = None,
        revision_service: ArtifactRevisionService | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.revision_service = revision_service or ArtifactRevisionService(
            RevisionStore(self.output_dir)
        )

    def regenerate_scene_script(
        self,
        topic: str,
        scene_id: str,
        *,
        mock: bool = False,
    ) -> ArtifactRevision:
        topic_id = validate_topic_id(topic)
        if not scene_id or not scene_id.strip():
            raise ValidationError("scene_id is required")

        outline_json = load_selected_outline(topic_id)
        scenes_json = load_selected_scene_plan(topic_id)
        scene_json = _find_scene(scenes_json, scene_id.strip())
        config = load_generation_config(self.data_dir / topic_id)
        facts_path = self.output_dir / topic_id / "facts.yaml"
        facts_text = _read_facts_text(str(facts_path)) if facts_path.exists() else ""
        scene_script = StructuredTextGenerationService(
            mock=mock,
            config=config,
        ).generate_scene_script(
            topic=topic_id,
            outline_json=outline_json,
            scene_json=scene_json,
            facts_text=facts_text,
        )

        return self.revision_service.create_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id=scene_id.strip()),
            scene_script.to_dict(),
            status="generated",
            metadata={
                "selective_regeneration": True,
                "scene_id": scene_id.strip(),
            },
        )

    def regenerate_scene(
        self,
        topic: str,
        scene_id: str,
        *,
        mock: bool = False,
    ) -> ArtifactRevision:
        topic_id = validate_topic_id(topic)
        if not scene_id or not scene_id.strip():
            raise ValidationError("scene_id is required")

        outline_json = load_selected_outline(topic_id)
        scenes_json = load_selected_scene_plan(topic_id)
        scene_json = _find_scene(scenes_json, scene_id.strip())
        config = load_generation_config(self.data_dir / topic_id)
        facts_path = self.output_dir / topic_id / "facts.yaml"
        facts_text = _read_facts_text(str(facts_path)) if facts_path.exists() else ""
        scene = StructuredTextGenerationService(
            mock=mock,
            config=config,
        ).generate_scene(
            topic=topic_id,
            outline_json=outline_json,
            scenes_json=scenes_json,
            scene_json=scene_json,
            facts_text=facts_text,
        )

        return self.revision_service.create_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENES, item_id=scene_id.strip()),
            scene.to_dict(),
            status="generated",
            metadata={
                "selective_regeneration": True,
                "scene_id": scene_id.strip(),
            },
        )


def _find_scene(scenes_json: dict, scene_id: str) -> dict:
    scenes = scenes_json.get("scenes")
    if not isinstance(scenes, list):
        raise ValidationError("selected scenes artifact must contain scenes list")
    for scene in scenes:
        if isinstance(scene, dict) and scene.get("id") == scene_id:
            return scene
    raise ValidationError(f"Scene not found: {scene_id}")
