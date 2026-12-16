"""Inspect uploaded media and attach it to the correct project and scene."""

from __future__ import annotations

import hashlib
import io
import re
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol
from uuid import uuid4

from core.application.topic.validation import (
    resolve_topic_path,
    validate_topic_id,
)
from core.application.assets.streaming_ingest import StagedUpload
from core.infrastructure.storage.atomic import (
    atomic_write_bytes,
    atomic_write_json,
)
from core.infrastructure.storage.paths import (
    DATA_DIR,
    OUTPUT_DIR,
    ensure_within_root,
)
from exceptions.validation import ValidationError


class _WorkspaceReader(Protocol):
    def get_workspace(self, topic_id: str) -> Any:
        ...


ASSET_KINDS = {
    "scene_audio": {
        "extensions": {".wav", ".mp3", ".m4a", ".aac", ".flac"},
        "max_bytes": 200 * 1024 * 1024,
        "scene_required": True,
        "directory": "audio/scenes",
    },
    "final_voiceover": {
        "extensions": {".wav", ".mp3", ".m4a", ".aac", ".flac"},
        "max_bytes": 500 * 1024 * 1024,
        "scene_required": False,
        "directory": "audio/final",
    },
    "background_music": {
        "extensions": {".wav", ".mp3", ".m4a", ".aac", ".flac"},
        "max_bytes": 500 * 1024 * 1024,
        "scene_required": False,
        "directory": "audio/music",
    },
    "scene_image": {
        "extensions": {".png", ".jpg", ".jpeg", ".webp"},
        "max_bytes": 50 * 1024 * 1024,
        "scene_required": True,
        "directory": "visuals/scenes",
    },
    "thumbnail": {
        "extensions": {".png", ".jpg", ".jpeg", ".webp"},
        "max_bytes": 50 * 1024 * 1024,
        "scene_required": False,
        "directory": "visuals/thumbnail",
    },
    "subtitle": {
        "extensions": {".srt", ".vtt"},
        "max_bytes": 5 * 1024 * 1024,
        "scene_required": False,
        "directory": "subtitles",
    },
}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")


class ManualAssetService:
    def __init__(
        self,
        *,
        data_dir: Path | None = None,
        output_dir: Path | None = None,
        workspace_service: _WorkspaceReader | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DATA_DIR
        self.output_dir = (
            Path(output_dir) if output_dir is not None else OUTPUT_DIR
        )
        self.workspace = workspace_service

    def list_assets(self, topic_id: str) -> dict[str, Any]:
        topic_id = self._require_topic(topic_id)
        index = self._load_index(topic_id)
        return {
            "topic_id": topic_id,
            "assets": list(index["assets"]),
            "background_music": index.get("background_music"),
            "youtube_metadata": index.get(
                "youtube_metadata",
                _default_youtube_metadata(topic_id),
            ),
        }

    def import_asset(
        self,
        topic_id: str,
        *,
        kind: str,
        filename: str,
        content: bytes | StagedUpload,
        scene_id: str | None = None,
    ) -> dict[str, Any]:
        topic_id = self._require_topic(topic_id)
        spec = ASSET_KINDS.get(kind)
        if spec is None:
            raise ValidationError(f"unsupported asset kind: {kind}")
        scene_id = self._validate_scene_id(scene_id, required=bool(
            spec["scene_required"]
        ))
        original_name = _validate_filename(filename)
        extension = Path(original_name).suffix.lower()
        if extension not in spec["extensions"]:
            allowed = ", ".join(sorted(spec["extensions"]))
            raise ValidationError(
                f"unsupported {kind} extension; allowed: {allowed}"
            )
        size_bytes = _content_size(content)
        if size_bytes == 0:
            raise ValidationError("asset file must not be empty")
        if size_bytes > int(spec["max_bytes"]):
            raise ValidationError(
                f"asset file exceeds {spec['max_bytes']} bytes"
            )
        self._require_active_scene(topic_id, scene_id)
        media = _inspect_media(extension, content)
        content_sha256 = _content_sha256(content)
        index = self._load_index(topic_id)
        if any(
            asset["kind"] == kind
            and asset.get("scene_id") == scene_id
            and asset["original_name"].casefold() == original_name.casefold()
            for asset in index["assets"]
        ):
            raise ValidationError(
                "an asset with this name already exists for the target"
            )
        asset_id = f"asset_{uuid4().hex}"
        stored_name = (
            f"{_safe_stem(Path(original_name).stem)}"
            f"_{asset_id[-8:]}{extension}"
        )
        relative_dir = Path(str(spec["directory"]))
        if scene_id is not None:
            relative_dir /= scene_id
        relative_path = relative_dir / stored_name
        target = ensure_within_root(
            self._asset_root(topic_id) / relative_path,
            self._asset_root(topic_id),
        )
        record = {
            "asset_id": asset_id,
            "kind": kind,
            "scene_id": scene_id,
            "original_name": original_name,
            "stored_path": relative_path.as_posix(),
            "extension": extension,
            "size_bytes": size_bytes,
            "content_sha256": content_sha256,
            "duplicate_of_asset_id": next(
                (
                    item["asset_id"]
                    for item in index["assets"]
                    if item.get("content_sha256") == content_sha256
                ),
                None,
            ),
            "readable": True,
            "media": media,
            "imported_at": _timestamp(),
        }
        if isinstance(content, StagedUpload):
            content.publish_to(target)
        else:
            atomic_write_bytes(target, content)
        try:
            index["assets"].append(record)
            self._save_index(topic_id, index)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return record

    def delete_asset(
        self,
        topic_id: str,
        asset_id: str,
    ) -> dict[str, Any]:
        topic_id = self._require_topic(topic_id)
        index = self._load_index(topic_id)
        asset = next(
            (
                item
                for item in index["assets"]
                if item["asset_id"] == asset_id
            ),
            None,
        )
        if asset is None:
            raise ValidationError(f"asset not found: {asset_id}")
        path = self.asset_path(topic_id, asset)
        path.unlink(missing_ok=True)
        index["assets"] = [
            item
            for item in index["assets"]
            if item["asset_id"] != asset_id
        ]
        self._save_index(topic_id, index)
        return {"asset_id": asset_id, "deleted": True}

    def get_asset(
        self,
        topic_id: str,
        asset_id: str,
    ) -> dict[str, Any]:
        listing = self.list_assets(topic_id)
        asset = next(
            (
                item
                for item in listing["assets"]
                if item["asset_id"] == asset_id
            ),
            None,
        )
        if asset is None:
            raise ValidationError(f"asset not found: {asset_id}")
        return asset

    def asset_path(
        self,
        topic_id: str,
        asset: Mapping[str, Any],
    ) -> Path:
        relative = asset.get("stored_path")
        if not isinstance(relative, str):
            raise ValidationError("asset stored path is invalid")
        path = ensure_within_root(
            self._asset_root(topic_id) / relative,
            self._asset_root(topic_id),
        )
        if not path.is_file():
            raise ValidationError("asset file is missing")
        return path

    def update_background_music(
        self,
        topic_id: str,
        metadata: Mapping[str, Any],
    ) -> dict[str, Any]:
        topic_id = self._require_topic(topic_id)
        value = _metadata_fields(
            metadata,
            {"title", "artist", "license", "source_url", "notes"},
        )
        index = self._load_index(topic_id)
        index["background_music"] = value
        self._save_index(topic_id, index)
        return value

    def update_youtube_metadata(
        self,
        topic_id: str,
        metadata: Mapping[str, Any],
    ) -> dict[str, Any]:
        topic_id = self._require_topic(topic_id)
        unknown = set(metadata) - {"title", "description", "tags"}
        if unknown:
            raise ValidationError(
                "unknown YouTube metadata fields: "
                + ", ".join(sorted(unknown))
            )
        title = metadata.get("title", "")
        description = metadata.get("description", "")
        tags = metadata.get("tags", [])
        if not isinstance(title, str) or not isinstance(description, str):
            raise ValidationError(
                "YouTube title and description must be strings"
            )
        if not isinstance(tags, list) or not all(
            isinstance(tag, str) and tag.strip() for tag in tags
        ):
            raise ValidationError(
                "YouTube tags must be a list of non-empty strings"
            )
        value = {
            "title": title.strip(),
            "description": description.strip(),
            "tags": [tag.strip() for tag in tags],
        }
        index = self._load_index(topic_id)
        index["youtube_metadata"] = value
        self._save_index(topic_id, index)
        return value

    def _require_topic(self, topic_id: str) -> str:
        topic_id = validate_topic_id(topic_id)
        if not resolve_topic_path(self.data_dir, topic_id).is_dir():
            raise ValidationError(f"Unknown topic: {topic_id}")
        return topic_id

    def _asset_root(self, topic_id: str) -> Path:
        topic_root = resolve_topic_path(self.output_dir, topic_id)
        return ensure_within_root(
            topic_root / "text_factory" / "manual_assets",
            topic_root,
        )

    def _index_path(self, topic_id: str) -> Path:
        return self._asset_root(topic_id) / "index.json"

    def _require_active_scene(
        self,
        topic_id: str,
        scene_id: str | None,
    ) -> None:
        if scene_id is None or self.workspace is None:
            return
        workspace = self.workspace.get_workspace(topic_id).to_dict()
        active_ids = {
            scene["scene_id"]
            for scene in workspace["scenes"]["scenes"]
        }
        if scene_id not in active_ids:
            raise ValidationError(f"active scene not found: {scene_id}")

    def _load_index(self, topic_id: str) -> dict[str, Any]:
        path = self._index_path(topic_id)
        if not path.exists():
            return {
                "schema_version": 1,
                "topic_id": topic_id,
                "assets": [],
                "background_music": None,
                "youtube_metadata": _default_youtube_metadata(topic_id),
            }
        try:
            import json

            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as exc:
            raise ValidationError(f"invalid asset index: {exc}") from exc
        if (
            not isinstance(value, dict)
            or value.get("topic_id") != topic_id
            or not isinstance(value.get("assets"), list)
        ):
            raise ValidationError("invalid asset index structure")
        return value

    def _save_index(
        self,
        topic_id: str,
        index: dict[str, Any],
    ) -> None:
        index["updated_at"] = _timestamp()
        atomic_write_json(self._index_path(topic_id), index)

    @staticmethod
    def _validate_scene_id(
        scene_id: str | None,
        *,
        required: bool,
    ) -> str | None:
        if scene_id is None:
            if required:
                raise ValidationError("scene_id is required for this asset")
            return None
        if not isinstance(scene_id, str):
            raise ValidationError("scene_id must be a string")
        return validate_topic_id(scene_id)


def _inspect_media(
    extension: str,
    content: bytes | StagedUpload,
) -> dict[str, Any]:
    prefix = content.prefix if isinstance(content, StagedUpload) else content[:512]
    if extension == ".png" and not prefix.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError("PNG file signature is invalid")
    if extension in {".jpg", ".jpeg"} and not (
        _content_size(content) >= 2
        and prefix.startswith(b"\xff\xd8")
        and _content_suffix(content, 2) == b"\xff\xd9"
    ):
        raise ValidationError("JPEG file signature is invalid")
    if extension == ".webp" and not (
        _content_size(content) >= 12
        and prefix[:4] == b"RIFF"
        and prefix[8:12] == b"WEBP"
    ):
        raise ValidationError("WebP file signature is invalid")
    if extension == ".flac" and not prefix.startswith(b"fLaC"):
        raise ValidationError("FLAC file signature is invalid")
    if extension == ".mp3" and not (
        prefix.startswith(b"ID3")
        or (
            len(prefix) >= 2
            and prefix[0] == 0xFF
            and prefix[1] & 0xE0 == 0xE0
        )
    ):
        raise ValidationError("MP3 file signature is invalid")
    if extension == ".aac" and not (
        len(prefix) >= 2
        and prefix[0] == 0xFF
        and prefix[1] & 0xF6 == 0xF0
    ):
        raise ValidationError("AAC file signature is invalid")
    if extension == ".m4a" and not (
        _content_size(content) >= 12 and prefix[4:8] == b"ftyp"
    ):
        raise ValidationError("M4A file signature is invalid")
    if extension == ".wav":
        if not (
            _content_size(content) >= 12
            and prefix[:4] == b"RIFF"
            and prefix[8:12] == b"WAVE"
        ):
            raise ValidationError("WAV file signature is invalid")
        try:
            source = (
                str(content.path)
                if isinstance(content, StagedUpload)
                else io.BytesIO(content)
            )
            with wave.open(source, "rb") as audio:
                frames = audio.getnframes()
                rate = audio.getframerate()
                return {
                    "duration_sec": round(frames / rate, 3) if rate else None,
                    "channels": audio.getnchannels(),
                    "sample_rate": rate,
                }
        except (wave.Error, EOFError) as exc:
            raise ValidationError(f"WAV file is unreadable: {exc}") from exc
    if extension in {".srt", ".vtt"}:
        payload = (
            content.read_bytes(max_bytes=ASSET_KINDS["subtitle"]["max_bytes"])
            if isinstance(content, StagedUpload)
            else content
        )
        try:
            text = payload.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationError("subtitle file must be UTF-8") from exc
        if extension == ".srt" and "-->" not in text:
            raise ValidationError("SRT file has no timing cues")
        if extension == ".vtt" and not text.lstrip().startswith("WEBVTT"):
            raise ValidationError("VTT file must begin with WEBVTT")
        return {"cue_count": text.count("-->")}
    return {}


def _content_size(content: bytes | StagedUpload) -> int:
    return content.size_bytes if isinstance(content, StagedUpload) else len(content)


def _content_sha256(content: bytes | StagedUpload) -> str:
    return (
        content.content_sha256
        if isinstance(content, StagedUpload)
        else hashlib.sha256(content).hexdigest()
    )


def _content_suffix(content: bytes | StagedUpload, length: int) -> bytes:
    if isinstance(content, bytes):
        return content[-length:]
    with content.open() as stream:
        stream.seek(-length, 2)
        return stream.read(length)


def _validate_filename(filename: str) -> str:
    if not isinstance(filename, str) or not filename.strip():
        raise ValidationError("filename must be a non-empty string")
    value = filename.strip()
    if Path(value).name != value or "/" in value or "\\" in value:
        raise ValidationError("filename must not contain a path")
    if value in {".", ".."}:
        raise ValidationError("filename is invalid")
    return value


def _safe_stem(value: str) -> str:
    normalized = _SAFE_NAME_RE.sub("_", value).strip("._-")
    return (normalized or "asset")[:80]


def _metadata_fields(
    value: Mapping[str, Any],
    allowed: set[str],
) -> dict[str, str]:
    unknown = set(value) - allowed
    if unknown:
        raise ValidationError(
            "unknown metadata fields: " + ", ".join(sorted(unknown))
        )
    result: dict[str, str] = {}
    for field in sorted(allowed):
        raw = value.get(field, "")
        if not isinstance(raw, str):
            raise ValidationError(f"{field} must be a string")
        result[field] = raw.strip()
    return result


def _default_youtube_metadata(topic_id: str) -> dict[str, Any]:
    return {
        "title": topic_id.replace("_", " ").title(),
        "description": "",
        "tags": [],
    }


def _timestamp() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )
