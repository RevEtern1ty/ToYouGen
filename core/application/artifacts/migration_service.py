"""Import unversioned pipeline outputs into the revision store."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.approval import ApprovalPointer, ApprovalSource
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactRevision,
    ArtifactStatus,
    RevisionSource,
    calculate_content_sha256,
)
from core.infrastructure.storage.approval_store import ApprovalStore
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.infrastructure.storage.revision_store import RevisionStore
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


@dataclass(frozen=True)
class ArtifactMigrationResult:
    topic: str
    created_revisions: list[str] = field(default_factory=list)
    created_approvals: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "created_revisions": list(self.created_revisions),
            "created_approvals": list(self.created_approvals),
            "skipped": list(self.skipped),
        }


class ArtifactMigrationService:
    def __init__(
        self,
        output_dir: Path | None = None,
        revision_store: RevisionStore | None = None,
        approval_store: ApprovalStore | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.revision_store = revision_store or RevisionStore(self.output_dir)
        self.approval_store = approval_store or ApprovalStore(self.output_dir)
        self.clock = clock or _utc_now

    def migrate_topic(self, topic: str) -> ArtifactMigrationResult:
        topic_id = validate_topic_id(topic)
        topic_root = ensure_within_root(self.output_dir / topic_id, self.output_dir)
        result = ArtifactMigrationResult(topic=topic_id)

        self._migrate_json_artifact(
            topic_id,
            topic_root,
            result,
            artifact_ref=ArtifactRef(ArtifactKind.OUTLINE),
            top_level_name="outline.json",
            selected_name="outline_selected.json",
        )
        self._migrate_json_artifact(
            topic_id,
            topic_root,
            result,
            artifact_ref=ArtifactRef(ArtifactKind.SCENE_PLAN),
            top_level_name="scenes.json",
            selected_name="scenes_selected.json",
        )
        self._migrate_scene_scripts(topic_id, topic_root, result)
        self._migrate_final_script(topic_id, topic_root, result)

        return result

    def _migrate_json_artifact(
        self,
        topic: str,
        topic_root: Path,
        result: ArtifactMigrationResult,
        *,
        artifact_ref: ArtifactRef,
        top_level_name: str,
        selected_name: str,
    ) -> None:
        top_level_path = _legacy_path(topic_root, top_level_name)
        if not top_level_path.exists():
            result.skipped.append(f"missing:{top_level_name}")
            return

        content = read_json(top_level_path)
        selected_path = _legacy_path(
            topic_root,
            "text_generation",
            selected_name,
        )
        if selected_path.exists():
            selected_content = read_json(selected_path)
            if selected_content != content:
                raise ValidationError(
                    f"{top_level_name} does not match text_generation/{selected_name}"
                )

        revision_id = _migration_revision_id(artifact_ref)
        self._create_revision_if_missing(
            topic,
            result,
            artifact_ref,
            revision_id,
            content,
            legacy_path=top_level_name,
        )
        if selected_path.exists():
            self._approve_revision_if_missing(topic, result, artifact_ref, revision_id)
        if artifact_ref.kind == ArtifactKind.SCENE_PLAN:
            self._migrate_individual_scenes(
                topic,
                result,
                content,
                approve=selected_path.exists(),
            )

    def import_scene_plan(self, topic: str, content: dict, *, approve: bool) -> None:
        """Expand an imported aggregate plan without replacing its approval pointer."""
        topic = validate_topic_id(topic)
        self._migrate_individual_scenes(topic, ArtifactMigrationResult(topic), content, approve=approve)

    def _migrate_individual_scenes(
        self,
        topic: str,
        result: ArtifactMigrationResult,
        content: dict[str, Any],
        *,
        approve: bool,
    ) -> None:
        scenes = content.get("scenes")
        if not isinstance(scenes, list):
            raise ValidationError("scenes.json must contain a scenes list")
        for scene in scenes:
            if not isinstance(scene, dict):
                raise ValidationError("scenes.json scenes must be objects")
            scene_id = str(scene.get("id") or "").strip()
            if not scene_id:
                raise ValidationError("scene is missing id")
            artifact_ref = ArtifactRef(ArtifactKind.SCENE, item_id=scene_id)
            revision_id = _migration_revision_id(artifact_ref)
            self._create_revision_if_missing(
                topic,
                result,
                artifact_ref,
                revision_id,
                scene,
                legacy_path=f"scenes.json:{scene_id}",
            )
            if approve:
                self._approve_revision_if_missing(
                    topic,
                    result,
                    artifact_ref,
                    revision_id,
                )

    def _migrate_scene_scripts(
        self,
        topic: str,
        topic_root: Path,
        result: ArtifactMigrationResult,
    ) -> None:
        top_level_path = _legacy_path(topic_root, "scene_scripts.json")
        if not top_level_path.exists():
            result.skipped.append("missing:scene_scripts.json")
            return

        content = read_json(top_level_path)
        selected_path = _legacy_path(
            topic_root,
            "text_generation",
            "scene_scripts_selected.json",
        )
        if selected_path.exists():
            selected_content = read_json(selected_path)
            if selected_content != content:
                raise ValidationError(
                    "scene_scripts.json does not match text_generation/scene_scripts_selected.json"
                )

        scenes = content.get("scenes")
        if not isinstance(scenes, list):
            raise ValidationError("scene_scripts.json must contain a scenes list")

        for scene in scenes:
            if not isinstance(scene, dict):
                raise ValidationError("scene_scripts.json scenes must be objects")
            scene_id = str(scene.get("id") or "").strip()
            if not scene_id:
                raise ValidationError("scene script is missing id")
            artifact_ref = ArtifactRef(ArtifactKind.SCENE_SCRIPT, item_id=scene_id)
            revision_id = _migration_revision_id(artifact_ref)
            self._create_revision_if_missing(
                topic,
                result,
                artifact_ref,
                revision_id,
                scene,
                legacy_path=f"scene_scripts.json:{scene_id}",
            )
            if selected_path.exists():
                self._approve_revision_if_missing(
                    topic,
                    result,
                    artifact_ref,
                    revision_id,
                )

    def _migrate_final_script(
        self,
        topic: str,
        topic_root: Path,
        result: ArtifactMigrationResult,
    ) -> None:
        script_path = _legacy_path(topic_root, "script.txt")
        if not script_path.exists():
            result.skipped.append("missing:script.txt")
            return
        if not script_path.is_file():
            raise ValidationError(f"script path is not a file: {script_path}")

        content = script_path.read_text(encoding="utf-8")
        artifact_ref = ArtifactRef(ArtifactKind.FINAL_SCRIPT)
        revision_id = _migration_revision_id(artifact_ref)
        self._create_revision_if_missing(
            topic,
            result,
            artifact_ref,
            revision_id,
            content,
            legacy_path="script.txt",
        )
        self._approve_revision_if_missing(topic, result, artifact_ref, revision_id)

    def _create_revision_if_missing(
        self,
        topic: str,
        result: ArtifactMigrationResult,
        artifact_ref: ArtifactRef,
        revision_id: str,
        content: Any,
        *,
        legacy_path: str,
    ) -> None:
        revision_path = self.revision_store.revision_path(
            topic,
            artifact_ref,
            revision_id,
        )
        if revision_path.exists():
            result.skipped.append(f"revision:{revision_id}")
            return

        revision = ArtifactRevision(
            revision_id=revision_id,
            topic_id=topic,
            artifact_ref=artifact_ref,
            source=RevisionSource.MIGRATED,
            created_at=_format_timestamp(self.clock()),
            content_sha256=calculate_content_sha256(content),
            status=ArtifactStatus.MIGRATED,
            metadata={"legacy_path": legacy_path},
            content=content,
        )
        self.revision_store.save_revision(topic, revision)
        result.created_revisions.append(revision_id)

    def _approve_revision_if_missing(
        self,
        topic: str,
        result: ArtifactMigrationResult,
        artifact_ref: ArtifactRef,
        revision_id: str,
    ) -> None:
        approval_path = self.approval_store.approval_path(topic, artifact_ref)
        if approval_path.exists():
            result.skipped.append(f"approval:{artifact_ref.kind.value}")
            return

        approval = ApprovalPointer(
            topic_id=topic,
            artifact_ref=artifact_ref,
            approved_revision_id=revision_id,
            approved_content_sha256=self.revision_store.load_revision(
                topic,
                artifact_ref,
                revision_id,
            ).content_sha256,
            approved_at=_format_timestamp(self.clock()),
            approval_source=ApprovalSource.MIGRATION,
            metadata={
                "approved_by": "migration",
                "comment": "Migrated from legacy selected artifact",
            },
        )
        self.approval_store.save_approval(topic, approval)
        result.created_approvals.append(revision_id)


def _migration_revision_id(artifact_ref: ArtifactRef) -> str:
    parts = ["rev", "migrated", artifact_ref.kind.value]
    if artifact_ref.item_id:
        parts.append(artifact_ref.item_id)
    return "_".join(parts)


def _legacy_path(topic_root: Path, *parts: str) -> Path:
    return ensure_within_root(topic_root.joinpath(*parts), topic_root)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00",
        "Z",
    )
