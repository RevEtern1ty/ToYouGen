"""Persist narration records and locate their audio files."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.domain.audio import (
    AUDIO_SCHEMA_VERSION,
    AudioManifest,
    AudioRevision,
    AudioValidationReport,
    PronunciationEntry,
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


class AudioStore:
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
        scenes: dict[str, Any] = {}
        for scene_id, selection in index["scenes"].items():
            scene = dict(selection)
            scene["revisions"] = [
                self.load_revision(topic, revision_id).to_dict()
                for revision_id in selection["revision_ids"]
            ]
            scenes[scene_id] = scene
        return {
            "schema_version": AUDIO_SCHEMA_VERSION,
            "topic": topic,
            "scenes": scenes,
            "manifest": self.load_manifest(topic),
            "pronunciation": [
                item.to_dict() for item in self.list_pronunciation(topic)
            ],
            "updated_at": index.get("updated_at"),
        }

    def new_revision_paths(
        self,
        topic: str,
        scene_id: str,
        revision_id: str,
        audio_format: str,
    ) -> tuple[str, Path, Path]:
        topic = self._require_topic(topic)
        scene_id = validate_topic_id(scene_id)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        extension = _audio_extension(audio_format)
        relative = (
            Path("revisions")
            / scene_id
            / revision_id
            / f"audio{extension}"
        )
        audio_path = ensure_within_root(
            self._audio_root(topic) / relative,
            self._audio_root(topic),
        )
        metadata_path = audio_path.parent / "revision.json"
        return relative.as_posix(), audio_path, metadata_path

    def publish_revision(
        self,
        revision: AudioRevision,
        audio_bytes: bytes,
        *,
        cache_key: str | None = None,
    ) -> AudioRevision:
        topic = self._require_topic(revision.topic)
        if not isinstance(audio_bytes, bytes) or not audio_bytes:
            raise ValidationError("audio revision bytes must not be empty")
        if hashlib.sha256(audio_bytes).hexdigest() != revision.audio_sha256:
            raise ValidationError("audio revision checksum does not match bytes")
        relative, audio_path, metadata_path = self.new_revision_paths(
            topic,
            revision.scene_id,
            revision.audio_revision_id,
            revision.audio_format,
        )
        if relative != revision.source_path:
            raise ValidationError("audio revision source_path is not canonical")
        if audio_path.exists() or metadata_path.exists():
            raise ValidationError(
                f"audio revision already exists: {revision.audio_revision_id}"
            )
        index = self._load_index(topic)
        if revision.parent_audio_revision_id is not None:
            parent = self.load_revision(
                topic,
                revision.parent_audio_revision_id,
            )
            if parent.scene_id != revision.scene_id:
                raise ValidationError(
                    "normalized audio parent must belong to the same scene"
                )
        selection = index["scenes"].setdefault(
            revision.scene_id,
            _empty_scene_selection(),
        )
        selection["revision_ids"].append(revision.audio_revision_id)
        if revision.state == "draft":
            selection["draft_revision_id"] = revision.audio_revision_id
        else:
            selection["generated_revision_id"] = revision.audio_revision_id
        if cache_key is not None:
            _sha256(cache_key, "cache_key")
            index["cache"][cache_key] = revision.audio_revision_id
        index["updated_at"] = revision.created_at
        payload = json.dumps(
            revision.to_dict(),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ) + "\n"
        index_payload = json.dumps(
            index,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ) + "\n"
        atomic_publish_files(
            {
                audio_path: lambda path: path.write_bytes(audio_bytes),
                metadata_path: lambda path: path.write_text(
                    payload,
                    encoding="utf-8",
                ),
                self._index_path(topic): lambda path: path.write_text(
                    index_payload,
                    encoding="utf-8",
                ),
            }
        )
        return revision

    def load_revision(
        self,
        topic: str,
        revision_id: str,
    ) -> AudioRevision:
        topic = self._require_topic(topic)
        revision_id = _safe_storage_id(revision_id, "revision_id")
        matches = list(
            self._audio_root(topic).glob(
                f"revisions/*/{revision_id}/revision.json"
            )
        )
        if len(matches) != 1:
            raise ValidationError(f"audio revision not found: {revision_id}")
        try:
            payload = json.loads(matches[0].read_text(encoding="utf-8"))
            revision = AudioRevision.from_dict(payload)
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(
                f"invalid audio revision {revision_id}: {exc}"
            ) from exc
        if revision.topic != topic:
            raise ValidationError("audio revision topic does not match path")
        path = self.audio_path(topic, revision)
        if _sha256_file(path) != revision.audio_sha256:
            raise ValidationError("audio revision file checksum mismatch")
        return revision

    def audio_path(self, topic: str, revision: AudioRevision) -> Path:
        topic = self._require_topic(topic)
        path = ensure_within_root(
            self._audio_root(topic) / revision.source_path,
            self._audio_root(topic),
        )
        if not path.is_file():
            raise ValidationError("audio revision file is missing")
        return path

    def cached_revision(
        self,
        topic: str,
        cache_key: str,
    ) -> AudioRevision | None:
        _sha256(cache_key, "cache_key")
        revision_id = self._load_index(topic)["cache"].get(cache_key)
        if not isinstance(revision_id, str):
            return None
        try:
            return self.load_revision(topic, revision_id)
        except ValidationError:
            return None

    def approve_revision(
        self,
        topic: str,
        scene_id: str,
        revision_id: str,
        *,
        approved_at: str,
        approved_by: str,
    ) -> dict[str, Any]:
        topic = self._require_topic(topic)
        scene_id = validate_topic_id(scene_id)
        revision = self.load_revision(topic, revision_id)
        if revision.scene_id != scene_id:
            raise ValidationError("audio revision does not belong to scene")
        report = self.load_validation(topic, revision_id)
        if report is None or not report.valid:
            raise ValidationError(
                "audio revision must pass validation before approval"
            )
        index = self._load_index(topic)
        selection = index["scenes"].get(scene_id)
        if not isinstance(selection, dict):
            raise ValidationError(f"audio scene not found: {scene_id}")
        selection["approved_revision_id"] = revision_id
        selection["approval"] = {
            "revision_id": revision_id,
            "approved_at": approved_at,
            "approved_by": approved_by,
        }
        index["updated_at"] = approved_at
        atomic_write_json(self._index_path(topic), index)
        return dict(selection["approval"])

    def selection(self, topic: str, scene_id: str) -> dict[str, Any]:
        topic = self._require_topic(topic)
        scene_id = validate_topic_id(scene_id)
        value = self._load_index(topic)["scenes"].get(scene_id)
        return dict(value) if isinstance(value, dict) else _empty_scene_selection()

    def save_validation(
        self,
        topic: str,
        report: AudioValidationReport,
    ) -> None:
        revision = self.load_revision(topic, report.audio_revision_id)
        if revision.audio_sha256 != report.audio_sha256:
            raise ValidationError(
                "audio validation checksum does not match revision"
            )
        atomic_write_json(
            self._validation_path(topic, report.audio_revision_id),
            report.to_dict(),
        )

    def load_validation(
        self,
        topic: str,
        revision_id: str,
    ) -> AudioValidationReport | None:
        path = self._validation_path(topic, revision_id)
        if not path.is_file():
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return AudioValidationReport(
                **{
                    **value,
                    "errors": tuple(value.get("errors", [])),
                    "warnings": tuple(value.get("warnings", [])),
                }
            )
        except (OSError, UnicodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValidationError(f"invalid audio validation report: {exc}") from exc

    def save_manifest(self, manifest: AudioManifest) -> None:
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
            raise ValidationError(f"invalid audio manifest: {exc}") from exc
        if not isinstance(value, dict):
            raise ValidationError("invalid audio manifest root")
        return value

    def list_pronunciation(self, topic: str) -> tuple[PronunciationEntry, ...]:
        topic = self._require_topic(topic)
        path = self._pronunciation_path(topic)
        if not path.is_file():
            return ()
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid pronunciation dictionary: {exc}") from exc
        if not isinstance(value, dict) or not isinstance(value.get("entries"), list):
            raise ValidationError("invalid pronunciation dictionary structure")
        entries = tuple(
            PronunciationEntry.from_dict(item)
            for item in value["entries"]
        )
        if len({item.entry_id for item in entries}) != len(entries):
            raise ValidationError("pronunciation entry IDs must be unique")
        return entries

    def save_pronunciation(
        self,
        topic: str,
        entries: tuple[PronunciationEntry, ...],
        *,
        updated_at: str,
    ) -> tuple[PronunciationEntry, ...]:
        topic = self._require_topic(topic)
        if len({item.entry_id for item in entries}) != len(entries):
            raise ValidationError("pronunciation entry IDs must be unique")
        atomic_write_json(
            self._pronunciation_path(topic),
            {
                "schema_version": AUDIO_SCHEMA_VERSION,
                "topic": topic,
                "entries": [item.to_dict() for item in entries],
                "updated_at": updated_at,
            },
        )
        return entries

    def _require_topic(self, topic: str) -> str:
        topic = validate_topic_id(topic)
        if not resolve_topic_path(self.data_dir, topic).is_dir():
            raise ValidationError(f"Unknown topic: {topic}")
        return topic

    def _audio_root(self, topic: str) -> Path:
        output_root = resolve_topic_path(self.output_dir, topic)
        return ensure_within_root(
            output_root / "text_factory" / "audio",
            output_root,
        )

    def _index_path(self, topic: str) -> Path:
        return self._audio_root(topic) / "index.json"

    def _validation_path(self, topic: str, revision_id: str) -> Path:
        revision_id = _safe_storage_id(revision_id, "revision_id")
        return ensure_within_root(
            self._audio_root(topic) / "validation" / f"{revision_id}.json",
            self._audio_root(topic),
        )

    def _manifest_path(self, topic: str) -> Path:
        return self._audio_root(topic) / "manifest.json"

    def _pronunciation_path(self, topic: str) -> Path:
        data_root = resolve_topic_path(self.data_dir, topic)
        return ensure_within_root(
            data_root / "pronunciation.json",
            data_root,
        )

    def _load_index(self, topic: str) -> dict[str, Any]:
        path = self._index_path(topic)
        if not path.is_file():
            return {
                "schema_version": AUDIO_SCHEMA_VERSION,
                "topic": topic,
                "scenes": {},
                "cache": {},
                "updated_at": None,
            }
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"invalid audio index: {exc}") from exc
        if (
            not isinstance(value, dict)
            or value.get("schema_version") != AUDIO_SCHEMA_VERSION
            or value.get("topic") != topic
            or not isinstance(value.get("scenes"), dict)
            or not isinstance(value.get("cache"), dict)
        ):
            raise ValidationError("invalid audio index structure")
        for scene_id, selection in value["scenes"].items():
            validate_topic_id(scene_id)
            _validate_selection(selection)
        return value


def _empty_scene_selection() -> dict[str, Any]:
    return {
        "revision_ids": [],
        "generated_revision_id": None,
        "draft_revision_id": None,
        "approved_revision_id": None,
        "approval": None,
    }


def _validate_selection(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValidationError("audio scene selection must be an object")
    expected = set(_empty_scene_selection())
    if set(value) != expected:
        raise ValidationError("audio scene selection fields are invalid")
    if not isinstance(value["revision_ids"], list) or not all(
        isinstance(item, str) for item in value["revision_ids"]
    ):
        raise ValidationError("audio revision_ids must be a list of strings")


def _audio_extension(audio_format: str) -> str:
    value = str(audio_format).casefold()
    extensions = {
        "aac": ".aac",
        "alaw": ".alaw",
        "flac": ".flac",
        "m4a": ".m4a",
        "mp3": ".mp3",
        "opus": ".opus",
        "pcm": ".pcm",
        "ulaw": ".ulaw",
        "wav": ".wav",
    }
    if value not in extensions:
        raise ValidationError(f"unsupported audio format: {audio_format}")
    return extensions[value]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_storage_id(value: str, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{name} must be a non-empty string")
    if not all(character.isalnum() or character in "_.-" for character in value):
        raise ValidationError(f"{name} must be storage-safe")
    return value


def _sha256(value: str, name: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValidationError(f"{name} must be a lowercase SHA-256")
