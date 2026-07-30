from __future__ import annotations

from pathlib import Path

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.domain.prompts.template import PromptStage
from core.infrastructure.storage import artifact_paths
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.revision_store import RevisionStore
from core.infrastructure.storage.topic_registry import list_topics
from core.service.dto.topic_workspace_dto import (
    ArtifactWorkspaceDTO,
    PromptWorkspaceDTO,
    TopicWorkspaceDTO,
)
from exceptions.validation import ValidationError


class TopicWorkspaceService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        approval_store: ApprovalStore | None = None,
        prompt_store: PromptTemplateStore | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.draft_store = draft_store or DraftStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)
        self.prompt_store = prompt_store or PromptTemplateStore(self.output_dir)

    def load_workspace(self, topic: str) -> TopicWorkspaceDTO:
        topic_id = validate_topic_id(topic)
        topics = list_topics()
        entry = topics.get(topic_id)
        if not entry:
            raise ValidationError(f"Topic not found: {topic_id}")

        return TopicWorkspaceDTO(
            topic=topic_id,
            status=entry.status,
            artifacts=[
                self._artifact_summary(topic_id, artifact_ref)
                for artifact_ref in self._artifact_refs(topic_id)
            ],
            prompts=[
                self._prompt_summary(topic_id, stage)
                for stage in PromptStage
            ],
        )

    def _artifact_refs(self, topic: str) -> list[ArtifactRef]:
        refs = [
            ArtifactRef(ArtifactKind.OUTLINE),
            ArtifactRef(ArtifactKind.SCENES),
            ArtifactRef(ArtifactKind.FINAL_SCRIPT),
        ]
        scene_scripts_root = artifact_paths.artifact_root(
            self.output_dir,
            topic,
            ArtifactRef(ArtifactKind.SCENE_SCRIPT),
        )
        if scene_scripts_root.exists() and scene_scripts_root.is_dir():
            for child in sorted(scene_scripts_root.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    refs.append(
                        ArtifactRef(
                            ArtifactKind.SCENE_SCRIPT,
                            item_id=child.name,
                        )
                    )
        return refs

    def _artifact_summary(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> ArtifactWorkspaceDTO:
        revisions = self.revision_store.list_revisions(topic, artifact_ref)
        current_revision_id = revisions[-1].revision_id if revisions else None
        draft = None
        draft_path = self.draft_store.current_draft_path(topic, artifact_ref)
        if draft_path.exists():
            draft = self.draft_store.load_current_draft(topic, artifact_ref)

        approval = None
        approval_path = self.approval_store.approval_path(topic, artifact_ref)
        if approval_path.exists():
            approval = self.approval_store.load_approval(topic, artifact_ref)

        known_revision_ids = {revision.revision_id for revision in revisions}
        draft_is_stale = bool(
            draft
            and (
                draft.is_stale
                or draft.base_revision_id not in known_revision_ids
            )
        )
        approval_is_stale = bool(
            approval and approval.metadata.get("is_stale") is True
        )
        return ArtifactWorkspaceDTO(
            artifact_ref=artifact_ref.to_dict(),
            revision_count=len(revisions),
            current_revision_id=current_revision_id,
            current_draft=draft.to_dict() if draft else None,
            approval=approval.to_dict() if approval else None,
            is_stale=draft_is_stale or approval_is_stale,
        )

    def _prompt_summary(self, topic: str, stage: PromptStage) -> PromptWorkspaceDTO:
        revisions = self.prompt_store.list_revisions(topic, stage)
        current_revision_id = None
        current_path = self.prompt_store.current_pointer_path(topic, stage)
        if current_path.exists():
            current_revision_id = self.prompt_store.load_current_revision_id(topic, stage)

        return PromptWorkspaceDTO(
            stage=stage.value,
            revision_count=len(revisions),
            current_revision_id=current_revision_id,
        )
