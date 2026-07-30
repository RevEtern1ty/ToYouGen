from __future__ import annotations

from pathlib import Path
from copy import deepcopy
from typing import Any

from core.application.artifacts.draft_service import ArtifactDraftService
from core.application.artifacts.resolution_service import ArtifactResolutionService
from core.application.artifacts.scene_plan_service import SCENES_REF
from core.application.config.generation_config_loader import load_generation_config
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef, ArtifactRevision
from core.infrastructure.storage.paths import DATA_DIR, OUTPUT_DIR
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.application.artifacts.revision_service import ArtifactRevisionService
from core.production.content.generate_outline import _read_facts_text
from core.production.content.text_generation import StructuredTextGenerationService
from core.production.content import assemble_script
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
        self.revision_store = self.revision_service.revision_store
        self.draft_store = DraftStore(self.output_dir)
        self.resolver = ArtifactResolutionService(
            self.output_dir,
            revision_store=self.revision_store,
            draft_store=self.draft_store,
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

        outline_json = self.resolver.resolve(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
            require_approval=True,
        ).content
        scenes_json = self.resolver.resolve(
            topic_id,
            SCENES_REF,
            require_approval=True,
        ).content
        scene_json = _find_scene(scenes_json, scene_id.strip())
        config = load_generation_config(self.data_dir / topic_id)
        facts_path = self.output_dir / topic_id / "facts.yaml"
        facts_text = _read_facts_text(str(facts_path)) if facts_path.exists() else ""
        generation = StructuredTextGenerationService(
            mock=mock,
            config=config,
            output_dir=self.output_dir,
        )
        scene_script = generation.generate_scene_script(
            topic=topic_id,
            outline_json=outline_json,
            scene_json=scene_json,
            facts_text=facts_text,
        )

        trace = generation.prompt_trace(f"scene_script:{scene_id.strip()}")
        return self.revision_service.create_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id=scene_id.strip()),
            scene_script.to_dict(),
            status="generated",
            prompt_revision_id=trace.get("prompt_revision_id"),
            generation_run_id=trace.get("generation_run_id"),
            provider=trace.get("provider"),
            model=trace.get("model"),
            metadata={
                "selective_regeneration": True,
                "scene_id": scene_id.strip(),
                "render_id": trace.get("render_id"),
                "configuration_sha256": trace.get("configuration_sha256"),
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

        outline_json = self.resolver.resolve(
            topic_id,
            ArtifactRef(ArtifactKind.OUTLINE),
            require_approval=True,
        ).content
        scenes_json = self.resolver.resolve(
            topic_id,
            SCENES_REF,
            require_approval=True,
        ).content
        scene_json = _find_scene(scenes_json, scene_id.strip())
        config = load_generation_config(self.data_dir / topic_id)
        facts_path = self.output_dir / topic_id / "facts.yaml"
        facts_text = _read_facts_text(str(facts_path)) if facts_path.exists() else ""
        generation = StructuredTextGenerationService(
            mock=mock,
            config=config,
            output_dir=self.output_dir,
        )
        scene = generation.generate_scene(
            topic=topic_id,
            outline_json=outline_json,
            scenes_json=scenes_json,
            scene_json=scene_json,
            facts_text=facts_text,
        )

        trace = generation.prompt_trace(f"scene:{scene_id.strip()}")
        return self.revision_service.create_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENES, item_id=scene_id.strip()),
            scene.to_dict(),
            status="generated",
            prompt_revision_id=trace.get("prompt_revision_id"),
            generation_run_id=trace.get("generation_run_id"),
            provider=trace.get("provider"),
            model=trace.get("model"),
            metadata={
                "selective_regeneration": True,
                "scene_id": scene_id.strip(),
                "render_id": trace.get("render_id"),
                "configuration_sha256": trace.get("configuration_sha256"),
            },
        )

    def integrate_scene_revision(
        self,
        topic: str,
        scene_id: str,
        revision_id: str,
    ):
        topic_id = validate_topic_id(topic)
        approved_scenes = self.resolver.resolve(
            topic_id,
            SCENES_REF,
            require_approval=True,
        )
        if approved_scenes.target_kind != "revision":
            raise ValidationError("Approved scenes must resolve to an immutable revision")
        replacement = self.revision_store.load_revision(
            topic_id,
            ArtifactRef(ArtifactKind.SCENES, item_id=scene_id),
            revision_id,
        ).content
        content = deepcopy(approved_scenes.content)
        scenes = content.get("scenes")
        if not isinstance(scenes, list):
            raise ValidationError("Approved scenes artifact must contain scenes list")
        replaced = False
        for index, scene in enumerate(scenes):
            if isinstance(scene, dict) and scene.get("id") == scene_id:
                scenes[index] = replacement
                replaced = True
                break
        if not replaced:
            raise ValidationError(f"Scene not found: {scene_id}")
        return ArtifactDraftService(
            self.draft_store,
            self.revision_store,
        ).save_current_draft(
            topic_id,
            SCENES_REF,
            base_revision_id=approved_scenes.target_id,
            base_sha256=approved_scenes.content_sha256,
            content=content,
            editor_state={
                "integrated_scene_id": scene_id,
                "integrated_revision_id": revision_id,
            },
        )

    def build_downstream_plan(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> dict[str, Any]:
        topic_id = validate_topic_id(topic)
        affected = {
            ArtifactKind.OUTLINE: ["scenes", "scene_scripts", "final_script", "quality"],
            ArtifactKind.SCENES: ["scene_scripts", "final_script", "quality"],
            ArtifactKind.SCENE_SCRIPT: ["final_script", "quality"],
            ArtifactKind.FINAL_SCRIPT: ["quality"],
        }[artifact_ref.kind]
        approval_path = self.resolver.approval_store.approval_path(
            topic_id,
            artifact_ref,
        )
        approved = approval_path.exists()
        return {
            "topic": topic_id,
            "artifact_ref": artifact_ref.to_dict(),
            "current_state": "current" if approved else "required_approval",
            "affected_downstream": [
                {
                    "artifact": name,
                    "state": "would_run" if approved else "blocked",
                    "reason": (
                        "approved upstream will be used"
                        if approved
                        else f"{artifact_ref.kind.value} approval is required"
                    ),
                }
                for name in affected
            ],
        }

    def reassemble_final_script(self, topic: str) -> dict:
        topic_id = validate_topic_id(topic)
        return assemble_script.run(
            topic_id,
            {"scene_scripts_path": "approved-revisions"},
        )


def _find_scene(scenes_json: dict, scene_id: str) -> dict:
    scenes = scenes_json.get("scenes")
    if not isinstance(scenes, list):
        raise ValidationError("selected scenes artifact must contain scenes list")
    for scene in scenes:
        if isinstance(scene, dict) and scene.get("id") == scene_id:
            return scene
    raise ValidationError(f"Scene not found: {scene_id}")
