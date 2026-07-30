from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from core.application.artifacts.draft_service import ArtifactDraftService
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.draft_store import DraftStore
from core.infrastructure.storage.paths import OUTPUT_DIR
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.text_generation.models import ScenesDocument
from core.production.content.text_generation.validators import validate_scenes
from exceptions.validation import ValidationError


SCENES_REF = ArtifactRef(ArtifactKind.SCENES)


class ScenePlanService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        draft_store: DraftStore | None = None,
        draft_service: ArtifactDraftService | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.draft_store = draft_store or DraftStore(self.output_dir)
        self.draft_service = draft_service or ArtifactDraftService(
            self.draft_store,
            self.revision_store,
        )

    def reorder_scenes(
        self,
        topic: str,
        *,
        base_revision_id: str,
        base_sha256: str,
        scene_ids: list[str],
        updated_by: str = "user",
    ) -> ArtifactDraft:
        base_revision = self.revision_store.load_revision(
            topic,
            SCENES_REF,
            base_revision_id,
        )
        if base_revision.content_sha256 != base_sha256:
            raise ValidationError("base_sha256 does not match base revision")

        content = self._source_content(topic, base_revision_id, base_sha256)
        reordered = reorder_scene_content(content, scene_ids)
        return self.draft_service.save_current_draft(
            topic,
            SCENES_REF,
            base_revision_id=base_revision_id,
            base_sha256=base_sha256,
            content=reordered,
            updated_by=updated_by,
            editor_state={"scene_order": list(scene_ids)},
        )

    def _source_content(
        self,
        topic: str,
        base_revision_id: str,
        base_sha256: str,
    ) -> dict:
        draft_path = self.draft_store.current_draft_path(topic, SCENES_REF)
        if not draft_path.exists():
            return deepcopy(
                self.revision_store.load_revision(
                    topic,
                    SCENES_REF,
                    base_revision_id,
                ).content
            )

        draft = self.draft_store.load_current_draft(topic, SCENES_REF)
        if (
            draft.base_revision_id != base_revision_id
            or draft.base_sha256 != base_sha256
        ):
            raise ValidationError("current scenes draft is based on another revision")
        return deepcopy(draft.content)


def reorder_scene_content(content: object, scene_ids: list[str]) -> dict:
    if not isinstance(content, dict):
        raise ValidationError("scenes content must be an object")
    scenes = content.get("scenes")
    if not isinstance(scenes, list) or not all(
        isinstance(scene, dict) for scene in scenes
    ):
        raise ValidationError("scenes content must contain a scenes list")

    normalized_ids = [str(scene_id).strip() for scene_id in scene_ids]
    if not normalized_ids or any(not scene_id for scene_id in normalized_ids):
        raise ValidationError("scene_ids must contain non-empty scene ids")
    if len(set(normalized_ids)) != len(normalized_ids):
        raise ValidationError("scene_ids must not contain duplicates")

    scenes_by_id = {}
    for scene in scenes:
        scene_id = str(scene.get("id") or "").strip()
        if not scene_id:
            raise ValidationError("scene id cannot be empty")
        if scene_id in scenes_by_id:
            raise ValidationError(f"duplicate scene id: {scene_id}")
        scenes_by_id[scene_id] = scene

    current_ids = set(scenes_by_id)
    requested_ids = set(normalized_ids)
    if requested_ids != current_ids:
        missing = sorted(current_ids - requested_ids)
        unknown = sorted(requested_ids - current_ids)
        raise ValidationError(
            f"scene_ids must match existing scenes; missing={missing}, unknown={unknown}"
        )

    reordered = deepcopy(content)
    reordered["scenes"] = [
        {**deepcopy(scenes_by_id[scene_id]), "order": index}
        for index, scene_id in enumerate(normalized_ids, start=1)
    ]
    validate_scenes(ScenesDocument.from_dict(reordered))
    return reordered
