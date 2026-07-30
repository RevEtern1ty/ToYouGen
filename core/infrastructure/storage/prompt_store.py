from __future__ import annotations

from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.prompts.template import (
    PromptStage,
    PromptTemplateRevision,
    RenderedPrompt,
)
from core.infrastructure.storage.artifact_paths import (
    TEXT_FACTORY_DIR_NAME,
    validate_storage_id,
)
from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json


class PromptTemplateStore:
    def __init__(self, output_dir: Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR

    def save_revision(self, topic: str, revision: PromptTemplateRevision) -> Path:
        validate_storage_id(revision.revision_id, "prompt revision_id")
        path = self.revision_path(topic, revision.stage, revision.revision_id)
        if path.exists():
            raise FileExistsError(f"Prompt revision already exists: {revision.revision_id}")
        return atomic_write_json(path, revision.to_dict())

    def load_revision(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str,
    ) -> PromptTemplateRevision:
        return PromptTemplateRevision.from_dict(
            read_json(self.revision_path(topic, stage, revision_id))
        )

    def list_revisions(
        self,
        topic: str,
        stage: PromptStage,
    ) -> list[PromptTemplateRevision]:
        root = self.stage_root(topic, stage)
        if not root.exists():
            return []
        return [
            PromptTemplateRevision.from_dict(read_json(path))
            for path in sorted(root.glob("*.json"))
            if path.name != "current.json"
        ]

    def save_current_pointer(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str,
        *,
        updated_at: str,
    ) -> Path:
        validate_storage_id(revision_id, "prompt revision_id")
        payload = {
            "schema_version": 1,
            "stage": PromptStage(stage).value,
            "revision_id": revision_id,
            "updated_at": updated_at,
        }
        return atomic_write_json(self.current_pointer_path(topic, stage), payload)

    def load_current_revision_id(self, topic: str, stage: PromptStage) -> str:
        data = read_json(self.current_pointer_path(topic, stage))
        revision_id = data.get("revision_id")
        if not isinstance(revision_id, str) or not revision_id:
            raise ValueError("current prompt pointer is missing revision_id")
        return revision_id

    def load_current_revision(
        self,
        topic: str,
        stage: PromptStage,
    ) -> PromptTemplateRevision:
        return self.load_revision(topic, stage, self.load_current_revision_id(topic, stage))

    def save_rendered_prompt(self, topic: str, rendered: RenderedPrompt) -> tuple[Path, Path]:
        validate_storage_id(rendered.render_id, "render_id")
        root = self.render_root(topic) / rendered.render_id
        text_path = root / f"{rendered.stage.value}.txt"
        metadata_path = root / "metadata.json"
        atomic_write_text(text_path, rendered.combined_text)
        atomic_write_json(metadata_path, rendered.to_dict())
        return text_path, metadata_path

    def revision_path(
        self,
        topic: str,
        stage: PromptStage,
        revision_id: str,
    ) -> Path:
        validate_storage_id(revision_id, "prompt revision_id")
        return self.stage_root(topic, stage) / f"{revision_id}.json"

    def current_pointer_path(self, topic: str, stage: PromptStage) -> Path:
        return self.stage_root(topic, stage) / "current.json"

    def stage_root(self, topic: str, stage: PromptStage) -> Path:
        stage_value = PromptStage(stage).value
        validate_storage_id(stage_value, "prompt stage")
        return self.templates_root(topic) / stage_value

    def templates_root(self, topic: str) -> Path:
        return self.prompt_root(topic) / "templates"

    def render_root(self, topic: str) -> Path:
        return self.prompt_root(topic) / "rendered"

    def prompt_root(self, topic: str) -> Path:
        topic_id = validate_topic_id(topic)
        topic_root = ensure_within_root(self.output_dir / topic_id, self.output_dir)
        text_factory_root = ensure_within_root(
            topic_root / TEXT_FACTORY_DIR_NAME,
            topic_root,
        )
        return ensure_within_root(text_factory_root / "prompts", text_factory_root)
