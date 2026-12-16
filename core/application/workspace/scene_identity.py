"""Preserve scene identifiers across edits and legacy plan migrations."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.application.artifacts.compatibility_service import (
    ArtifactCompatibilityService,
)
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.dtos import DraftSaveRequest
from core.domain.artifacts.approval import ApprovalSource
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.infrastructure.storage.atomic import atomic_write_json
from core.infrastructure.storage.paths import ensure_within_root
from exceptions.validation import ValidationError


class SceneIdentityService:
    def __init__(
        self,
        output_dir: Path | None = None,
        editor: ArtifactEditorService | None = None,
    ) -> None:
        self.editor = editor or ArtifactEditorService(output_dir)
        self.compatibility = ArtifactCompatibilityService(
            self.editor.output_dir,
            self.editor.resolution_service,
        )
        self.scene_plan_ref = ArtifactRef(ArtifactKind.SCENE_PLAN)

    def ensure_stable_scene_ids(
        self,
        topic_id: str,
    ) -> dict[str, Any] | None:
        state = self.editor.get_state(
            topic_id,
            self.scene_plan_ref,
            allow_missing=True,
        )
        if state.content is None:
            return None
        if not isinstance(state.content, dict):
            raise ValidationError("scene plan content must be an object")

        normalized, id_mapping, changed = _normalize_scene_document(
            topic_id,
            state.content,
        )
        plan_was_approved = (
            state.active_source == "approved"
            and state.approval is not None
        )
        if changed:
            if state.draft is not None:
                self.editor.save_draft(
                    topic_id,
                    self.scene_plan_ref,
                    DraftSaveRequest(
                        content=normalized,
                        expected_content_sha256=(
                            state.draft.current_content_sha256
                        ),
                        base_revision_id=state.draft.base_revision_id,
                        base_content_sha256=(
                            state.draft.base_content_sha256
                        ),
                        updated_by="scene_identity_migration",
                    ),
                    validate_content=_validate_scene_document_shape,
                    metadata={"stable_scene_id_migration": True},
                )
            else:
                parent_revision_id = (
                    state.target_id
                    if state.active_source in {"revision", "approved"}
                    else None
                )
                revision = self.editor.revision_service.create_revision(
                    topic_id,
                    self.scene_plan_ref,
                    normalized,
                    source=ArtifactSource.MIGRATED,
                    parent_revision_id=parent_revision_id,
                    status=ArtifactStatus.MIGRATED,
                    metadata={"stable_scene_id_migration": True},
                )
                if plan_was_approved:
                    self.editor.approval_service.approve_revision(
                        topic_id,
                        self.scene_plan_ref,
                        revision.revision_id,
                        approved_by="scene_identity_migration",
                        comment="Added stable scene identifiers",
                        approval_source=ApprovalSource.MIGRATION,
                    )

        self._ensure_individual_scene_revisions(
            topic_id,
            normalized,
            approve=plan_was_approved,
        )
        self._migrate_legacy_scene_scripts(
            topic_id,
            id_mapping,
            approve=plan_was_approved,
        )
        if changed and state.draft is None:
            self.compatibility.materialize_active(
                topic_id,
                self.scene_plan_ref,
            )
        return normalized

    def _ensure_individual_scene_revisions(
        self,
        topic_id: str,
        document: dict[str, Any],
        *,
        approve: bool,
    ) -> None:
        for scene in document["scenes"]:
            scene_id = scene["id"]
            artifact_ref = ArtifactRef(ArtifactKind.SCENE, scene_id)
            if self.editor.revision_store.has_revisions(
                topic_id,
                artifact_ref,
            ):
                continue
            revision = self.editor.revision_service.create_revision(
                topic_id,
                artifact_ref,
                scene,
                source=ArtifactSource.MIGRATED,
                status=ArtifactStatus.MIGRATED,
                metadata={"stable_scene_id_migration": True},
            )
            if approve:
                self.editor.approval_service.approve_revision(
                    topic_id,
                    artifact_ref,
                    revision.revision_id,
                    approved_by="scene_identity_migration",
                    comment="Migrated scene from aggregate scene plan",
                    approval_source=ApprovalSource.MIGRATION,
                )

    def _migrate_legacy_scene_scripts(
        self,
        topic_id: str,
        id_mapping: list[str],
        *,
        approve: bool,
    ) -> None:
        loaded = self._load_legacy_scene_scripts(topic_id)
        if loaded is None:
            return
        document, selected = loaded
        scenes = document.get("scenes")
        if not isinstance(scenes, list):
            raise ValidationError(
                "scene scripts document must contain a scenes list"
            )
        changed = False
        normalized_scripts: list[dict[str, Any]] = []
        for index, script in enumerate(scenes):
            if not isinstance(script, dict):
                raise ValidationError(
                    "scene script entries must be objects"
                )
            script_copy = dict(script)
            scene_id = _safe_scene_id(script_copy.get("id"))
            if scene_id is None:
                if index >= len(id_mapping):
                    raise ValidationError(
                        "scene script cannot be matched to a scene"
                    )
                scene_id = id_mapping[index]
                script_copy["id"] = scene_id
                changed = True
            artifact_ref = ArtifactRef(
                ArtifactKind.SCENE_SCRIPT,
                scene_id,
            )
            if not self.editor.revision_store.has_revisions(
                topic_id,
                artifact_ref,
            ):
                revision = self.editor.revision_service.create_revision(
                    topic_id,
                    artifact_ref,
                    script_copy,
                    source=ArtifactSource.MIGRATED,
                    status=ArtifactStatus.MIGRATED,
                    metadata={"stable_scene_id_migration": True},
                )
                if approve or selected:
                    self.editor.approval_service.approve_revision(
                        topic_id,
                        artifact_ref,
                        revision.revision_id,
                        approved_by="scene_identity_migration",
                        comment="Migrated scene script identity",
                        approval_source=ApprovalSource.MIGRATION,
                    )
            normalized_scripts.append(script_copy)

        if changed:
            normalized_document = dict(document)
            normalized_document["scenes"] = normalized_scripts
            topic_root = ensure_within_root(
                self.editor.output_dir / topic_id,
                self.editor.output_dir,
            )
            for parts in (
                ("scene_scripts.json",),
                ("text_generation", "scene_scripts_selected.json"),
            ):
                path = ensure_within_root(
                    topic_root.joinpath(*parts),
                    topic_root,
                )
                if path.exists():
                    atomic_write_json(path, normalized_document)

    def _load_legacy_scene_scripts(
        self,
        topic_id: str,
    ) -> tuple[dict[str, Any], bool] | None:
        topic_root = ensure_within_root(
            self.editor.output_dir / topic_id,
            self.editor.output_dir,
        )
        candidates = (
            (
                ensure_within_root(
                    topic_root
                    / "text_generation"
                    / "scene_scripts_selected.json",
                    topic_root,
                ),
                True,
            ),
            (
                ensure_within_root(
                    topic_root / "scene_scripts.json",
                    topic_root,
                ),
                False,
            ),
        )
        for path, selected in candidates:
            if not path.is_file():
                continue
            try:
                value = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise ValidationError(
                    f"invalid scene scripts document: {exc}"
                ) from exc
            if not isinstance(value, dict):
                raise ValidationError(
                    "scene scripts document must be an object"
                )
            return value, selected
        return None


def _normalize_scene_document(
    topic_id: str,
    content: dict[str, Any],
) -> tuple[dict[str, Any], list[str], bool]:
    scenes = content.get("scenes")
    if not isinstance(scenes, list):
        raise ValidationError("scene plan must contain a scenes list")
    normalized = dict(content)
    normalized["topic"] = str(content.get("topic") or topic_id)
    if normalized["topic"] != topic_id:
        raise ValidationError("scene plan topic does not match workspace")

    used: set[str] = set()
    changed = normalized != content
    result: list[dict[str, Any]] = []
    mapping: list[str] = []
    for index, raw_scene in enumerate(scenes):
        if not isinstance(raw_scene, dict):
            raise ValidationError("scene plan entries must be objects")
        scene = dict(raw_scene)
        scene_id = _safe_scene_id(scene.get("id"))
        if scene_id is None or scene_id in used:
            scene_id = _migration_scene_id(scene, index, used)
            scene["id"] = scene_id
            changed = True
        used.add(scene_id)
        expected_order = index + 1
        if scene.get("order") != expected_order:
            scene["order"] = expected_order
            changed = True
        result.append(scene)
        mapping.append(scene_id)
    normalized["scenes"] = result
    return normalized, mapping, changed


def _safe_scene_id(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        ArtifactRef(ArtifactKind.SCENE, value)
    except (TypeError, ValueError):
        return None
    return value


def _migration_scene_id(
    scene: dict[str, Any],
    index: int,
    used: set[str],
) -> str:
    payload = json.dumps(
        {
            "index": index,
            "scene": {
                key: value
                for key, value in scene.items()
                if key not in {"id", "order"}
            },
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    for size in range(12, 33, 4):
        candidate = f"scene_{digest[:size]}"
        if candidate not in used:
            return candidate
    raise ValidationError("could not assign a unique stable scene id")


def _validate_scene_document_shape(content: Any) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise ValidationError("scene plan content must be an object")
    scenes = content.get("scenes")
    if not isinstance(scenes, list):
        raise ValidationError("scene plan must contain a scenes list")
    return content
