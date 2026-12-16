"""Materialize versioned artifacts at the paths used by the batch pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from core.application.artifacts.resolution_service import (
    ArtifactResolutionService,
)
from core.application.topic.validation import validate_topic_id
from core.domain.artifacts.revision import ArtifactKind, ArtifactRef
from core.infrastructure.storage.atomic import atomic_publish_files
from core.infrastructure.storage.paths import OUTPUT_DIR, ensure_within_root
from core.production.content.text_generation.io import read_json
from exceptions.validation import ValidationError


class ArtifactCompatibilityService:
    def __init__(
        self,
        output_dir: Path | None = None,
        resolution_service: ArtifactResolutionService | None = None,
    ) -> None:
        self.output_dir = Path(output_dir) if output_dir is not None else OUTPUT_DIR
        self.resolution_service = resolution_service or ArtifactResolutionService(
            self.output_dir
        )

    def resolve_content(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> Any:
        return self.resolution_service.resolve(
            topic,
            artifact_ref,
            allow_legacy_fallback=True,
        ).content

    def materialize_active(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> Path | None:
        resolved = self.resolution_service.resolve(
            topic,
            artifact_ref,
            allow_legacy_fallback=True,
            allow_stale_approval=True,
        )
        paths = self._mirror_paths(topic, artifact_ref)
        if not paths:
            return None
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            text = str(resolved.content)
            writers = {path: _text_writer(text) for path in paths}
        else:
            payload = _json_payload(resolved.content)
            writers = {path: _text_writer(payload) for path in paths}
        atomic_publish_files(writers)
        return paths[-1]

    def active_scene_scripts_document(
        self,
        topic: str,
        base_document: dict[str, Any] | None = None,
        *,
        allow_stale_approval: bool = False,
    ) -> dict[str, Any]:
        document = (
            _copy_document(base_document)
            if base_document is not None
            else self._load_scene_scripts_mirror(topic)
        )
        scenes = document.get("scenes")
        if not isinstance(scenes, list):
            raise ValidationError("scene scripts document must contain a scenes list")
        selected: list[dict[str, Any]] = []
        for scene in scenes:
            if not isinstance(scene, dict):
                raise ValidationError("scene scripts entries must be objects")
            scene_id = str(scene.get("id") or "").strip()
            if not scene_id:
                raise ValidationError("scene script is missing id")
            resolved = self.resolution_service.resolve(
                topic,
                ArtifactRef(ArtifactKind.SCENE_SCRIPT, scene_id),
                allow_legacy_fallback=True,
                allow_stale_approval=allow_stale_approval,
            )
            if not isinstance(resolved.content, dict):
                raise ValidationError(
                    f"scene script revision must contain an object: {scene_id}"
                )
            selected.append(dict(resolved.content))
        document["scenes"] = selected
        return document

    def materialize_scene_scripts(
        self,
        topic: str,
        base_document: dict[str, Any] | None = None,
    ) -> Path:
        document = self.active_scene_scripts_document(
            topic,
            base_document,
            allow_stale_approval=True,
        )
        topic_root = self._topic_root(topic)
        paths = (
            self._topic_path(
                topic_root,
                "text_generation",
                "scene_scripts_selected.json",
            ),
            self._topic_path(topic_root, "scene_scripts.json"),
        )
        payload = _json_payload(document)
        atomic_publish_files({path: _text_writer(payload) for path in paths})
        return paths[-1]

    def _mirror_paths(
        self,
        topic: str,
        artifact_ref: ArtifactRef,
    ) -> tuple[Path, ...]:
        topic_root = self._topic_root(topic)
        if artifact_ref.kind == ArtifactKind.OUTLINE:
            return (
                self._topic_path(
                    topic_root,
                    "text_generation",
                    "outline_selected.json",
                ),
                self._topic_path(topic_root, "outline.json"),
            )
        if artifact_ref.kind == ArtifactKind.SCENE_PLAN:
            return (
                self._topic_path(
                    topic_root,
                    "text_generation",
                    "scenes_selected.json",
                ),
                self._topic_path(topic_root, "scenes.json"),
            )
        if artifact_ref.kind == ArtifactKind.FINAL_SCRIPT:
            return (self._topic_path(topic_root, "script.txt"),)
        return ()

    def _load_scene_scripts_mirror(self, topic: str) -> dict[str, Any]:
        topic_root = self._topic_root(topic)
        for path in (
            self._topic_path(
                topic_root,
                "text_generation",
                "scene_scripts_selected.json",
            ),
            self._topic_path(topic_root, "scene_scripts.json"),
        ):
            if path.exists():
                return read_json(path)
        raise ValidationError("no scene scripts compatibility mirror exists")

    def _topic_root(self, topic: str) -> Path:
        topic_id = validate_topic_id(topic)
        return ensure_within_root(self.output_dir / topic_id, self.output_dir)

    @staticmethod
    def _topic_path(topic_root: Path, *parts: str) -> Path:
        return ensure_within_root(topic_root.joinpath(*parts), topic_root)


def _copy_document(document: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(document, ensure_ascii=False))


def _json_payload(content: Any) -> str:
    try:
        return json.dumps(content, ensure_ascii=False, indent=2) + "\n"
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"artifact content cannot be materialized as JSON: {exc}"
        ) from exc


def _text_writer(text: str) -> Callable[[Path], object]:
    return lambda path: path.write_text(text, encoding="utf-8")
