"""Persist visual asset records and their scene associations."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.domain.visuals import (
    VISUAL_SCHEMA_VERSION,
    VISUAL_SLOT_KINDS,
    ThumbnailRevision,
    VisualAssetManifest,
    VisualAssetRevision,
    VisualPromptRevision,
    VisualValidationReport,
)
from core.infrastructure.storage.atomic import (
    atomic_publish_files,
    atomic_write_json,
)
from core.infrastructure.storage.paths import (
    DATA_DIR,
    OUTPUT_DIR,
    ensure_within_root,
)
from exceptions.validation import ValidationError


class VisualStore:
    """Persist immutable visual revisions and mutable slot selections."""

    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )

    def list_workspace(self, topic: str) -> dict[str, Any]:
        topic = self._require_topic(topic)
        index = self._load_index(topic)
        visual_root = self._visual_root(topic)
        scenes: dict[str, Any] = {}
        for scene_id, value in index["scenes"].items():
            prompts = value.get("prompts", _empty_prompt_selection())
            slots = value.get("slots", {})
            scenes[scene_id] = {
                "prompts": {
                    **prompts,
                    "revisions": [
                        self.load_prompt(topic, revision_id).to_dict()
                        for revision_id in prompts["revision_ids"]
                    ],
                },
                "slots": {
                    slot_kind: {
                        **selection,
                        "revisions": [
                            self._load_indexed_asset(
                                topic,
                                visual_root,
                                scene_id,
                                slot_kind,
                                revision_id,
                            ).to_dict()
                            for revision_id in selection["revision_ids"]
                        ],
                    }
                    for slot_kind, selection in slots.items()
                },
            }
        thumbnail = index["thumbnail"]
        return {
            "schema_version": VISUAL_SCHEMA_VERSION,
            "topic": topic,
            "scenes": scenes,
            "thumbnail": {
                **thumbnail,
                "revisions": [
                    self.load_thumbnail(topic, revision_id).to_dict()
                    for revision_id in thumbnail["revision_ids"]
                ],
            },
            "manifest": self.load_manifest(topic),
            "updated_at": index.get("updated_at"),
        }

    def publish_prompt(self, revision: VisualPromptRevision) -> None:
        topic = self._require_topic(revision.topic)
        path = self._prompt_path(
            topic,
            revision.scene_id,
            revision.prompt_revision_id,
        )
        if path.exists():
            raise ValidationError(
                f"visual prompt revision already exists: "
                f"{revision.prompt_revision_id}"
            )
        index = self._load_index(topic)
        scene = index["scenes"].setdefault(
            revision.scene_id,
            _empty_scene(),
        )
        selection = scene["prompts"]
        if revision.parent_prompt_revision_id is not None:
            if revision.parent_prompt_revision_id not in selection["revision_ids"]:
                raise ValidationError("visual prompt parent does not belong to scene")
        selection["revision_ids"].append(revision.prompt_revision_id)
        selection["active_revision_id"] = revision.prompt_revision_id
        index["updated_at"] = revision.created_at
        self._publish_json_and_index(path, revision.to_dict(), topic, index)

    def load_prompt(self, topic: str, revision_id: str) -> VisualPromptRevision:
        topic = self._require_topic(topic)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        matches = list(
            self._visual_root(topic).glob(
                f"prompts/*/{revision_id}/prompt.json"
            )
        )
        if len(matches) != 1:
            raise ValidationError(f"visual prompt not found: {revision_id}")
        try:
            value = json.loads(matches[0].read_text(encoding="utf-8"))
            revision = VisualPromptRevision.from_dict(value)
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(f"invalid visual prompt: {exc}") from exc
        if revision.topic != topic:
            raise ValidationError("visual prompt topic does not match path")
        return revision

    def publish_asset(
        self,
        revision: VisualAssetRevision,
        content: bytes,
        preview: bytes,
    ) -> None:
        topic = self._require_topic(revision.topic)
        if hashlib.sha256(content).hexdigest() != revision.content_sha256:
            raise ValidationError("visual asset checksum does not match bytes")
        if not preview.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError("visual asset preview must be PNG")
        source_path, preview_path, metadata_path = self.new_asset_paths(
            topic,
            revision.scene_id,
            revision.slot_kind,
            revision.asset_revision_id,
            revision.original_filename,
        )
        expected_source = source_path.relative_to(
            self._visual_root(topic)
        ).as_posix()
        expected_preview = preview_path.relative_to(
            self._visual_root(topic)
        ).as_posix()
        if revision.stored_path != expected_source:
            raise ValidationError("visual asset stored_path is not canonical")
        if revision.preview_path != expected_preview:
            raise ValidationError("visual asset preview_path is not canonical")
        if any(path.exists() for path in (source_path, preview_path, metadata_path)):
            raise ValidationError(
                f"visual asset revision already exists: "
                f"{revision.asset_revision_id}"
            )
        index = self._load_index(topic)
        scene = index["scenes"].setdefault(revision.scene_id, _empty_scene())
        selection = scene["slots"].setdefault(
            revision.slot_kind,
            _empty_slot(),
        )
        if revision.parent_asset_revision_id is not None:
            if revision.parent_asset_revision_id not in selection["revision_ids"]:
                raise ValidationError("visual asset parent does not belong to slot")
        selection["revision_ids"].append(revision.asset_revision_id)
        selection["active_revision_id"] = revision.asset_revision_id
        index["updated_at"] = revision.created_at
        atomic_publish_files(
            {
                source_path: lambda path: path.write_bytes(content),
                preview_path: lambda path: path.write_bytes(preview),
                metadata_path: lambda path: path.write_text(
                    _json_text(revision.to_dict()),
                    encoding="utf-8",
                ),
                self._index_path(topic): lambda path: path.write_text(
                    _json_text(index),
                    encoding="utf-8",
                ),
            }
        )

    def new_asset_paths(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        revision_id: str,
        filename: str,
    ) -> tuple[Path, Path, Path]:
        topic = self._require_topic(topic)
        scene_id = validate_topic_id(scene_id)
        if slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        revision_id = _safe_storage_id(revision_id, "revision_id")
        extension = _safe_extension(filename)
        root = self._visual_root(topic)
        directory = ensure_within_root(
            root / "revisions" / scene_id / slot_kind / revision_id,
            root,
        )
        return (
            directory / f"original{extension}",
            directory / "preview.png",
            directory / "revision.json",
        )

    def load_asset(self, topic: str, revision_id: str) -> VisualAssetRevision:
        topic = self._require_topic(topic)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        visual_root = self._visual_root(topic)
        matches = list(
            visual_root.glob(
                f"revisions/*/*/{revision_id}/revision.json"
            )
        )
        if len(matches) != 1:
            raise ValidationError(f"visual asset not found: {revision_id}")
        return self._load_asset_record(
            topic,
            visual_root,
            revision_id,
            matches[0],
        )

    def _load_indexed_asset(
        self,
        topic: str,
        visual_root: Path,
        scene_id: str,
        slot_kind: str,
        revision_id: str,
    ) -> VisualAssetRevision:
        scene_id = validate_topic_id(scene_id)
        if slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        revision_id = _safe_storage_id(revision_id, "revision_id")
        metadata_path = (
            visual_root
            / "revisions"
            / scene_id
            / slot_kind
            / revision_id
            / "revision.json"
        )
        return self._load_asset_record(
            topic,
            visual_root,
            revision_id,
            metadata_path,
            expected_scene_id=scene_id,
            expected_slot_kind=slot_kind,
            indexed_directory=metadata_path.parent,
        )

    def _load_asset_record(
        self,
        topic: str,
        visual_root: Path,
        revision_id: str,
        metadata_path: Path,
        *,
        expected_scene_id: str | None = None,
        expected_slot_kind: str | None = None,
        indexed_directory: Path | None = None,
    ) -> VisualAssetRevision:
        if not metadata_path.is_file():
            raise ValidationError(f"visual asset not found: {revision_id}")
        try:
            value = json.loads(metadata_path.read_text(encoding="utf-8"))
            revision = VisualAssetRevision.from_dict(value)
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(f"invalid visual asset: {exc}") from exc
        if revision.topic != topic or revision.asset_revision_id != revision_id:
            raise ValidationError("visual asset identity does not match path")
        if (
            expected_scene_id is not None
            and revision.scene_id != expected_scene_id
        ):
            raise ValidationError("visual asset scene does not match index")
        if (
            expected_slot_kind is not None
            and revision.slot_kind != expected_slot_kind
        ):
            raise ValidationError("visual asset slot does not match index")
        if indexed_directory is not None:
            source_path = indexed_directory / (
                f"original{_safe_extension(revision.original_filename)}"
            )
            preview_path = indexed_directory / "preview.png"
            if revision.stored_path != source_path.relative_to(
                visual_root
            ).as_posix():
                raise ValidationError("visual asset stored_path is not canonical")
            if revision.preview_path != preview_path.relative_to(
                visual_root
            ).as_posix():
                raise ValidationError("visual asset preview_path is not canonical")
            if not source_path.is_file():
                raise ValidationError("visual asset file is missing")
            path = source_path
        else:
            path = self._revision_file_from_root(
                visual_root,
                revision.stored_path,
                "visual asset",
            )
        if _sha256_file(path) != revision.content_sha256:
            raise ValidationError("visual asset file checksum mismatch")
        return revision

    def asset_path(self, topic: str, revision: VisualAssetRevision) -> Path:
        return self._revision_file(topic, revision.stored_path, "visual asset")

    def asset_preview_path(
        self,
        topic: str,
        revision: VisualAssetRevision,
    ) -> Path:
        return self._revision_file(topic, revision.preview_path, "visual preview")

    def publish_thumbnail(
        self,
        revision: ThumbnailRevision,
        content: bytes,
        preview: bytes,
    ) -> None:
        topic = self._require_topic(revision.topic)
        if hashlib.sha256(content).hexdigest() != revision.content_sha256:
            raise ValidationError("thumbnail checksum does not match bytes")
        if not preview.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationError("thumbnail preview must be PNG")
        source_path, preview_path, metadata_path = self.new_thumbnail_paths(
            topic,
            revision.thumbnail_revision_id,
            revision.original_filename,
        )
        root = self._visual_root(topic)
        if revision.stored_path != source_path.relative_to(root).as_posix():
            raise ValidationError("thumbnail stored_path is not canonical")
        if revision.preview_path != preview_path.relative_to(root).as_posix():
            raise ValidationError("thumbnail preview_path is not canonical")
        if any(path.exists() for path in (source_path, preview_path, metadata_path)):
            raise ValidationError(
                f"thumbnail revision already exists: "
                f"{revision.thumbnail_revision_id}"
            )
        index = self._load_index(topic)
        selection = index["thumbnail"]
        if revision.parent_thumbnail_revision_id is not None:
            if (
                revision.parent_thumbnail_revision_id
                not in selection["revision_ids"]
            ):
                raise ValidationError("thumbnail parent does not belong to topic")
        selection["revision_ids"].append(revision.thumbnail_revision_id)
        selection["active_revision_id"] = revision.thumbnail_revision_id
        index["updated_at"] = revision.created_at
        atomic_publish_files(
            {
                source_path: lambda path: path.write_bytes(content),
                preview_path: lambda path: path.write_bytes(preview),
                metadata_path: lambda path: path.write_text(
                    _json_text(revision.to_dict()),
                    encoding="utf-8",
                ),
                self._index_path(topic): lambda path: path.write_text(
                    _json_text(index),
                    encoding="utf-8",
                ),
            }
        )

    def new_thumbnail_paths(
        self,
        topic: str,
        revision_id: str,
        filename: str,
    ) -> tuple[Path, Path, Path]:
        topic = self._require_topic(topic)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        extension = _safe_extension(filename)
        root = self._visual_root(topic)
        directory = ensure_within_root(
            root / "thumbnails" / revision_id,
            root,
        )
        return (
            directory / f"original{extension}",
            directory / "preview.png",
            directory / "revision.json",
        )

    def load_thumbnail(self, topic: str, revision_id: str) -> ThumbnailRevision:
        topic = self._require_topic(topic)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        path = self._visual_root(topic) / "thumbnails" / revision_id / "revision.json"
        if not path.is_file():
            raise ValidationError(f"thumbnail not found: {revision_id}")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            revision = ThumbnailRevision.from_dict(value)
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(f"invalid thumbnail: {exc}") from exc
        if revision.topic != topic:
            raise ValidationError("thumbnail topic does not match path")
        if (
            _sha256_file(self.thumbnail_path(topic, revision))
            != revision.content_sha256
        ):
            raise ValidationError("thumbnail file checksum mismatch")
        return revision

    def thumbnail_path(self, topic: str, revision: ThumbnailRevision) -> Path:
        return self._revision_file(topic, revision.stored_path, "thumbnail")

    def thumbnail_preview_path(
        self,
        topic: str,
        revision: ThumbnailRevision,
    ) -> Path:
        return self._revision_file(topic, revision.preview_path, "thumbnail preview")

    def approve_asset(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        revision_id: str,
        *,
        approved_at: str,
        approved_by: str,
    ) -> dict[str, Any]:
        topic = self._require_topic(topic)
        revision = self.load_asset(topic, revision_id)
        if revision.scene_id != scene_id or revision.slot_kind != slot_kind:
            raise ValidationError("visual revision does not belong to slot")
        self._require_valid_report(topic, revision_id, revision.content_sha256)
        index = self._load_index(topic)
        selection = _existing_slot(index, scene_id, slot_kind)
        if revision_id not in selection["revision_ids"]:
            raise ValidationError("visual revision does not belong to slot")
        selection["approved_revision_id"] = revision_id
        selection["approval"] = {
            "revision_id": revision_id,
            "approved_at": approved_at,
            "approved_by": approved_by,
        }
        index["updated_at"] = approved_at
        atomic_write_json(self._index_path(topic), index)
        return dict(selection["approval"])

    def approve_thumbnail(
        self,
        topic: str,
        revision_id: str,
        *,
        approved_at: str,
        approved_by: str,
    ) -> dict[str, Any]:
        topic = self._require_topic(topic)
        revision = self.load_thumbnail(topic, revision_id)
        self._require_valid_report(topic, revision_id, revision.content_sha256)
        index = self._load_index(topic)
        selection = index["thumbnail"]
        if revision_id not in selection["revision_ids"]:
            raise ValidationError("thumbnail revision does not belong to topic")
        selection["approved_revision_id"] = revision_id
        selection["approval"] = {
            "revision_id": revision_id,
            "approved_at": approved_at,
            "approved_by": approved_by,
        }
        index["updated_at"] = approved_at
        atomic_write_json(self._index_path(topic), index)
        return dict(selection["approval"])

    def detach_slot(
        self,
        topic: str,
        scene_id: str,
        slot_kind: str,
        *,
        confirm_approved: bool = False,
    ) -> dict[str, Any]:
        topic = self._require_topic(topic)
        index = self._load_index(topic)
        selection = _existing_slot(index, scene_id, slot_kind)
        active = (
            selection["active_revision_id"]
            or selection["approved_revision_id"]
        )
        if active is None:
            return {"detached_revision_id": None, "history_preserved": True}
        if selection["approved_revision_id"] == active and not confirm_approved:
            raise ValidationError(
                "approved visual requires explicit detach confirmation"
            )
        selection["active_revision_id"] = None
        if selection["approved_revision_id"] == active:
            selection["approved_revision_id"] = None
            selection["approval"] = None
        atomic_write_json(self._index_path(topic), index)
        return {"detached_revision_id": active, "history_preserved": True}

    def save_validation(
        self,
        topic: str,
        report: VisualValidationReport,
    ) -> None:
        topic = self._require_topic(topic)
        atomic_write_json(
            self._validation_path(topic, report.target_revision_id),
            report.to_dict(),
        )

    def load_validation(
        self,
        topic: str,
        revision_id: str,
    ) -> VisualValidationReport | None:
        path = self._validation_path(topic, revision_id)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return VisualValidationReport(
                **{
                    **value,
                    "errors": tuple(value.get("errors", [])),
                    "warnings": tuple(value.get("warnings", [])),
                }
            )
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(f"invalid visual validation: {exc}") from exc

    def all_content_hashes(self, topic: str) -> tuple[str, ...]:
        stored = self.list_workspace(topic)
        values = []
        for scene in stored["scenes"].values():
            for slot in scene["slots"].values():
                values.extend(
                    revision["content_sha256"]
                    for revision in slot["revisions"]
                )
        values.extend(
            revision["content_sha256"]
            for revision in stored["thumbnail"]["revisions"]
        )
        return tuple(values)

    def save_manifest(self, manifest: VisualAssetManifest) -> None:
        atomic_write_json(
            self._manifest_path(manifest.topic),
            manifest.to_dict(),
        )

    def load_manifest(self, topic: str) -> dict[str, Any] | None:
        path = self._manifest_path(topic)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid visual manifest: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("invalid visual manifest root")
        return value

    def _require_valid_report(
        self,
        topic: str,
        revision_id: str,
        content_sha256: str,
    ) -> None:
        report = self.load_validation(topic, revision_id)
        if report is None or not report.valid:
            raise ValidationError("visual revision must pass validation")
        if report.content_sha256 != content_sha256:
            raise ValidationError("visual validation checksum is stale")

    def _require_topic(self, topic: str) -> str:
        topic = validate_topic_id(topic)
        if not resolve_topic_path(self.data_dir, topic).is_dir():
            raise ValidationError(f"Unknown topic: {topic}")
        return topic

    def _visual_root(self, topic: str) -> Path:
        output_root = resolve_topic_path(self.output_dir, topic)
        return ensure_within_root(
            output_root / "text_factory" / "visuals",
            output_root,
        )

    def _revision_file(self, topic: str, relative: str, label: str) -> Path:
        topic = self._require_topic(topic)
        return self._revision_file_from_root(
            self._visual_root(topic),
            relative,
            label,
        )

    @staticmethod
    def _revision_file_from_root(
        visual_root: Path,
        relative: str,
        label: str,
    ) -> Path:
        if not isinstance(relative, str) or not relative:
            raise ValidationError(f"{label} path is invalid")
        path = ensure_within_root(
            visual_root / relative,
            visual_root,
        )
        if not path.is_file():
            raise ValidationError(f"{label} file is missing")
        return path

    def _index_path(self, topic: str) -> Path:
        return self._visual_root(topic) / "index.json"

    def _prompt_path(self, topic: str, scene_id: str, revision_id: str) -> Path:
        scene_id = validate_topic_id(scene_id)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        return ensure_within_root(
            self._visual_root(topic)
            / "prompts"
            / scene_id
            / revision_id
            / "prompt.json",
            self._visual_root(topic),
        )

    def _validation_path(self, topic: str, revision_id: str) -> Path:
        revision_id = _safe_storage_id(revision_id, "revision_id")
        return ensure_within_root(
            self._visual_root(topic) / "validation" / f"{revision_id}.json",
            self._visual_root(topic),
        )

    def _manifest_path(self, topic: str) -> Path:
        return self._visual_root(topic) / "manifest.json"

    def _publish_json_and_index(
        self,
        path: Path,
        value: dict[str, Any],
        topic: str,
        index: dict[str, Any],
    ) -> None:
        atomic_publish_files(
            {
                path: lambda target: target.write_text(
                    _json_text(value),
                    encoding="utf-8",
                ),
                self._index_path(topic): lambda target: target.write_text(
                    _json_text(index),
                    encoding="utf-8",
                ),
            }
        )

    def _load_index(self, topic: str) -> dict[str, Any]:
        path = self._index_path(topic)
        if not path.is_file():
            return {
                "schema_version": VISUAL_SCHEMA_VERSION,
                "topic": topic,
                "scenes": {},
                "thumbnail": _empty_slot(),
                "updated_at": None,
            }
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid visual index: {exc}") from exc
        if (
            not isinstance(value, dict)
            or value.get("schema_version") != VISUAL_SCHEMA_VERSION
            or value.get("topic") != topic
            or not isinstance(value.get("scenes"), dict)
            or not isinstance(value.get("thumbnail"), dict)
        ):
            raise ValidationError("invalid visual index structure")
        _validate_slot(value["thumbnail"])
        for scene_id, scene in value["scenes"].items():
            validate_topic_id(scene_id)
            _validate_scene(scene)
        return value


def _empty_prompt_selection() -> dict[str, Any]:
    return {"revision_ids": [], "active_revision_id": None}


def _empty_slot() -> dict[str, Any]:
    return {
        "revision_ids": [],
        "active_revision_id": None,
        "approved_revision_id": None,
        "approval": None,
    }


def _empty_scene() -> dict[str, Any]:
    return {"prompts": _empty_prompt_selection(), "slots": {}}


def _validate_scene(value: Any) -> None:
    if not isinstance(value, dict) or set(value) != {"prompts", "slots"}:
        raise ValidationError("visual scene index is invalid")
    prompts = value["prompts"]
    if not isinstance(prompts, dict) or set(prompts) != set(
        _empty_prompt_selection()
    ):
        raise ValidationError("visual prompt selection is invalid")
    _validate_revision_ids(prompts["revision_ids"])
    active = prompts["active_revision_id"]
    if active is not None and active not in prompts["revision_ids"]:
        raise ValidationError("active visual prompt is not in history")
    if not isinstance(value["slots"], dict):
        raise ValidationError("visual slots must be an object")
    for slot_kind, selection in value["slots"].items():
        if slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot kind is invalid")
        _validate_slot(selection)


def _validate_slot(value: Any) -> None:
    if not isinstance(value, dict) or set(value) != set(_empty_slot()):
        raise ValidationError("visual slot selection is invalid")
    _validate_revision_ids(value["revision_ids"])
    for key in ("active_revision_id", "approved_revision_id"):
        revision_id = value[key]
        if revision_id is not None and revision_id not in value["revision_ids"]:
            raise ValidationError(f"{key} is not in visual history")
    if value["approval"] is not None and not isinstance(value["approval"], dict):
        raise ValidationError("visual approval is invalid")


def _validate_revision_ids(value: Any) -> None:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValidationError("visual revision_ids must be a list of strings")
    if len(set(value)) != len(value):
        raise ValidationError("visual revision_ids must be unique")


def _existing_slot(
    index: dict[str, Any],
    scene_id: str,
    slot_kind: str,
) -> dict[str, Any]:
    scene_id = validate_topic_id(scene_id)
    if slot_kind not in VISUAL_SLOT_KINDS:
        raise ValidationError("visual slot_kind is invalid")
    scene = index["scenes"].get(scene_id)
    if not isinstance(scene, dict):
        raise ValidationError(f"visual scene not found: {scene_id}")
    selection = scene["slots"].get(slot_kind)
    if not isinstance(selection, dict):
        raise ValidationError(f"visual slot not found: {slot_kind}")
    return selection


def _safe_extension(filename: str) -> str:
    if not isinstance(filename, str) or Path(filename).name != filename:
        raise ValidationError("filename must not contain a path")
    extension = Path(filename).suffix.casefold()
    if extension not in {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"}:
        raise ValidationError("visual filename extension is unsupported")
    return extension


def _safe_storage_id(value: str, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{name} must be a non-empty string")
    if not all(character.isalnum() or character in "_.-" for character in value):
        raise ValidationError(f"{name} must be storage-safe")
    return value


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _json_text(value: dict[str, Any]) -> str:
    return json.dumps(
        value,
        indent=2,
        sort_keys=True,
        ensure_ascii=False,
    ) + "\n"
