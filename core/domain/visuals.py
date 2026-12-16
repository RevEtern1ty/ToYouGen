"""Describe visual assets, prompt revisions and license metadata."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Mapping

from exceptions.validation import ValidationError


VISUAL_SCHEMA_VERSION = 1
VISUAL_SLOT_KINDS = frozenset(
    {"primary", "secondary", "detail", "transition"}
)
VISUAL_SOURCE_TYPES = frozenset(
    {"manual", "generated", "local", "cache"}
)
VISUAL_MEDIA_TYPES = frozenset({"image", "video"})
VISUAL_APPROVAL_STATES = frozenset({"draft", "approved"})
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ASPECT_RATIO_RE = re.compile(r"^[1-9][0-9]{0,3}:[1-9][0-9]{0,3}$")


@dataclass(frozen=True)
class LicenseMetadata:
    license_name: str = ""
    author: str = ""
    source_url: str = ""
    usage_notes: str = ""
    attribution_required: bool | None = None
    commercial_use_allowed: bool | None = None

    def __post_init__(self) -> None:
        for value, name in (
            (self.license_name, "license_name"),
            (self.author, "author"),
            (self.source_url, "source_url"),
            (self.usage_notes, "usage_notes"),
        ):
            if not isinstance(value, str):
                raise ValidationError(f"{name} must be a string")
        for value, name in (
            (self.attribution_required, "attribution_required"),
            (self.commercial_use_allowed, "commercial_use_allowed"),
        ):
            if value is not None and not isinstance(value, bool):
                raise ValidationError(f"{name} must be a boolean or null")

    @property
    def is_documented(self) -> bool:
        return bool(self.license_name.strip() or self.usage_notes.strip())

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "LicenseMetadata":
        return cls(**_strict_kwargs(value, cls, "license metadata"))


@dataclass(frozen=True)
class VisualPromptRevision:
    prompt_revision_id: str
    topic: str
    scene_id: str
    scene_script_revision_id: str
    description: str
    composition: str
    style: str
    subject: str
    environment: str
    camera: str
    lighting: str
    aspect_ratio: str
    negative_prompt: str
    consistency_notes: str
    channel_preset: str
    provider: str
    model: str
    created_at: str
    created_by: str
    parent_prompt_revision_id: str | None = None
    seed: int | None = None
    schema_version: int = VISUAL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_SCHEMA_VERSION:
            raise ValidationError("unsupported visual prompt schema_version")
        for value, name in (
            (self.prompt_revision_id, "prompt_revision_id"),
            (self.topic, "topic"),
            (self.scene_id, "scene_id"),
            (self.scene_script_revision_id, "scene_script_revision_id"),
        ):
            _safe_id(value, name)
        for value, name in (
            (self.description, "description"),
            (self.composition, "composition"),
            (self.style, "style"),
            (self.subject, "subject"),
            (self.environment, "environment"),
            (self.camera, "camera"),
            (self.lighting, "lighting"),
            (self.negative_prompt, "negative_prompt"),
            (self.consistency_notes, "consistency_notes"),
        ):
            if not isinstance(value, str):
                raise ValidationError(f"{name} must be a string")
        _required_text(self.description, "description")
        _aspect_ratio(self.aspect_ratio)
        _required_text(self.channel_preset, "channel_preset")
        _required_text(self.provider, "provider")
        _required_text(self.model, "model")
        _required_text(self.created_by, "created_by")
        _timestamp(self.created_at, "created_at")
        if self.parent_prompt_revision_id is not None:
            _safe_id(
                self.parent_prompt_revision_id,
                "parent_prompt_revision_id",
            )
        if self.seed is not None:
            _non_negative_int(self.seed, "seed")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VisualPromptRevision":
        return cls(**_strict_kwargs(value, cls, "visual prompt revision"))


@dataclass(frozen=True)
class VisualAssetRevision:
    asset_revision_id: str
    topic: str
    scene_id: str
    slot_kind: str
    scene_script_revision_id: str
    prompt_revision_id: str | None
    provider: str
    model: str
    source_type: str
    source_url: str | None
    original_filename: str
    stored_path: str
    preview_path: str
    content_sha256: str
    width: int
    height: int
    aspect_ratio: str
    mime_type: str
    size_bytes: int
    media_type: str
    duration_sec: float | None
    has_alpha: bool | None
    license: LicenseMetadata
    created_at: str
    approval_state: str = "draft"
    seed: int | None = None
    parent_asset_revision_id: str | None = None
    schema_version: int = VISUAL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_SCHEMA_VERSION:
            raise ValidationError("unsupported visual asset schema_version")
        for value, name in (
            (self.asset_revision_id, "asset_revision_id"),
            (self.topic, "topic"),
            (self.scene_id, "scene_id"),
            (self.scene_script_revision_id, "scene_script_revision_id"),
        ):
            _safe_id(value, name)
        if self.slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        if self.prompt_revision_id is not None:
            _safe_id(self.prompt_revision_id, "prompt_revision_id")
        if self.parent_asset_revision_id is not None:
            _safe_id(
                self.parent_asset_revision_id,
                "parent_asset_revision_id",
            )
        for value, name in (
            (self.provider, "provider"),
            (self.model, "model"),
            (self.original_filename, "original_filename"),
            (self.stored_path, "stored_path"),
            (self.preview_path, "preview_path"),
            (self.mime_type, "mime_type"),
        ):
            _required_text(value, name)
        if self.source_type not in VISUAL_SOURCE_TYPES:
            raise ValidationError("visual source_type is invalid")
        if self.media_type not in VISUAL_MEDIA_TYPES:
            raise ValidationError("visual media_type is invalid")
        if self.approval_state not in VISUAL_APPROVAL_STATES:
            raise ValidationError("visual approval_state is invalid")
        if self.source_url is not None:
            _required_text(self.source_url, "source_url")
        _sha256(self.content_sha256, "content_sha256")
        _positive_int(self.width, "width")
        _positive_int(self.height, "height")
        _aspect_ratio(self.aspect_ratio)
        _positive_int(self.size_bytes, "size_bytes")
        if self.duration_sec is not None:
            _positive_number(self.duration_sec, "duration_sec")
        if self.has_alpha is not None and not isinstance(self.has_alpha, bool):
            raise ValidationError("has_alpha must be a boolean or null")
        if not isinstance(self.license, LicenseMetadata):
            raise ValidationError("license must be LicenseMetadata")
        if self.seed is not None:
            _non_negative_int(self.seed, "seed")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "license": self.license.to_dict()}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "VisualAssetRevision":
        data = _strict_kwargs(value, cls, "visual asset revision")
        data["license"] = LicenseMetadata.from_dict(data.get("license", {}))
        return cls(**data)


@dataclass(frozen=True)
class SceneVisualSlot:
    scene_id: str
    slot_kind: str
    required: bool
    revision_ids: tuple[str, ...] = ()
    active_revision_id: str | None = None
    approved_revision_id: str | None = None
    approval_state: str = "draft"
    approved_at: str | None = None
    approved_by: str | None = None

    def __post_init__(self) -> None:
        _safe_id(self.scene_id, "scene_id")
        if self.slot_kind not in VISUAL_SLOT_KINDS:
            raise ValidationError("visual slot_kind is invalid")
        if not isinstance(self.required, bool):
            raise ValidationError("required must be a boolean")
        if not isinstance(self.revision_ids, tuple):
            raise ValidationError("revision_ids must be a tuple")
        for revision_id in self.revision_ids:
            _safe_id(revision_id, "asset revision ID")
        if len(set(self.revision_ids)) != len(self.revision_ids):
            raise ValidationError("slot revision IDs must be unique")
        for value, name in (
            (self.active_revision_id, "active_revision_id"),
            (self.approved_revision_id, "approved_revision_id"),
        ):
            if value is not None:
                _safe_id(value, name)
                if value not in self.revision_ids:
                    raise ValidationError(f"{name} must belong to the slot")
        if self.approval_state not in VISUAL_APPROVAL_STATES:
            raise ValidationError("slot approval_state is invalid")
        if self.approval_state == "approved" and not self.approved_revision_id:
            raise ValidationError("approved slot must reference a revision")
        if self.approved_at is not None:
            _timestamp(self.approved_at, "approved_at")
        if self.approved_by is not None:
            _required_text(self.approved_by, "approved_by")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "revision_ids": list(self.revision_ids)}


@dataclass(frozen=True)
class ThumbnailRevision:
    thumbnail_revision_id: str
    topic: str
    prompt: str
    provider: str
    model: str
    source_type: str
    source_url: str | None
    original_filename: str
    stored_path: str
    preview_path: str
    content_sha256: str
    width: int
    height: int
    aspect_ratio: str
    mime_type: str
    size_bytes: int
    title_safe_area: dict[str, float]
    license: LicenseMetadata
    created_at: str
    approval_state: str = "draft"
    seed: int | None = None
    parent_thumbnail_revision_id: str | None = None
    schema_version: int = VISUAL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_SCHEMA_VERSION:
            raise ValidationError("unsupported thumbnail schema_version")
        _safe_id(self.thumbnail_revision_id, "thumbnail_revision_id")
        _safe_id(self.topic, "topic")
        if not isinstance(self.prompt, str):
            raise ValidationError("prompt must be a string")
        for value, name in (
            (self.provider, "provider"),
            (self.model, "model"),
            (self.original_filename, "original_filename"),
            (self.stored_path, "stored_path"),
            (self.preview_path, "preview_path"),
            (self.mime_type, "mime_type"),
        ):
            _required_text(value, name)
        if self.source_type not in VISUAL_SOURCE_TYPES:
            raise ValidationError("thumbnail source_type is invalid")
        if self.source_url is not None:
            _required_text(self.source_url, "source_url")
        _sha256(self.content_sha256, "content_sha256")
        _positive_int(self.width, "width")
        _positive_int(self.height, "height")
        _aspect_ratio(self.aspect_ratio)
        _positive_int(self.size_bytes, "size_bytes")
        _title_safe_area(self.title_safe_area)
        if not isinstance(self.license, LicenseMetadata):
            raise ValidationError("license must be LicenseMetadata")
        if self.approval_state not in VISUAL_APPROVAL_STATES:
            raise ValidationError("thumbnail approval_state is invalid")
        if self.seed is not None:
            _non_negative_int(self.seed, "seed")
        if self.parent_thumbnail_revision_id is not None:
            _safe_id(
                self.parent_thumbnail_revision_id,
                "parent_thumbnail_revision_id",
            )
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "license": self.license.to_dict()}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ThumbnailRevision":
        data = _strict_kwargs(value, cls, "thumbnail revision")
        data["license"] = LicenseMetadata.from_dict(data.get("license", {}))
        return cls(**data)


@dataclass(frozen=True)
class VisualValidationReport:
    target_revision_id: str
    target_kind: str
    content_sha256: str
    status: str
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    metrics: dict[str, Any]
    validator_version: str
    created_at: str
    schema_version: int = VISUAL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_SCHEMA_VERSION:
            raise ValidationError("unsupported visual validation schema_version")
        _safe_id(self.target_revision_id, "target_revision_id")
        if self.target_kind not in {"asset", "thumbnail"}:
            raise ValidationError("visual validation target_kind is invalid")
        _sha256(self.content_sha256, "content_sha256")
        if self.status not in {"passed", "warning", "failed"}:
            raise ValidationError("visual validation status is invalid")
        if not isinstance(self.valid, bool):
            raise ValidationError("valid must be a boolean")
        if self.valid != (self.status != "failed"):
            raise ValidationError("visual validation valid/status mismatch")
        for values, name in (
            (self.errors, "errors"),
            (self.warnings, "warnings"),
        ):
            if not isinstance(values, tuple) or not all(
                isinstance(item, str) and item for item in values
            ):
                raise ValidationError(f"{name} must be a tuple of strings")
        if not isinstance(self.metrics, dict):
            raise ValidationError("metrics must be an object")
        _required_text(self.validator_version, "validator_version")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class VisualAssetManifest:
    manifest_id: str
    topic: str
    final_script_revision_id: str
    slots: tuple[SceneVisualSlot, ...]
    assets: tuple[dict[str, Any], ...]
    thumbnail_revision_id: str | None
    coverage_ready: bool
    created_at: str
    schema_version: int = VISUAL_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != VISUAL_SCHEMA_VERSION:
            raise ValidationError("unsupported visual manifest schema_version")
        _safe_id(self.manifest_id, "manifest_id")
        _safe_id(self.topic, "topic")
        _safe_id(self.final_script_revision_id, "final_script_revision_id")
        if not isinstance(self.slots, tuple):
            raise ValidationError("slots must be a tuple")
        keys = {(slot.scene_id, slot.slot_kind) for slot in self.slots}
        if len(keys) != len(self.slots):
            raise ValidationError("visual manifest slot keys must be unique")
        if not isinstance(self.assets, tuple) or not all(
            isinstance(item, dict) for item in self.assets
        ):
            raise ValidationError("assets must be a tuple of objects")
        if self.thumbnail_revision_id is not None:
            _safe_id(self.thumbnail_revision_id, "thumbnail_revision_id")
        if not isinstance(self.coverage_ready, bool):
            raise ValidationError("coverage_ready must be a boolean")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "slots": [slot.to_dict() for slot in self.slots],
            "assets": [dict(item) for item in self.assets],
        }


def _strict_kwargs(
    value: Mapping[str, Any],
    model_type: type,
    label: str,
) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{label} must be an object")
    allowed = set(model_type.__dataclass_fields__)
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )
    return dict(value)


def _required_text(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{name} must be a non-empty string")
    return value


def _safe_id(value: Any, name: str) -> str:
    _required_text(value, name)
    if not _SAFE_ID_RE.fullmatch(value):
        raise ValidationError(f"{name} must be storage-safe")
    return value


def _sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValidationError(f"{name} must be a lowercase SHA-256")
    return value


def _aspect_ratio(value: Any) -> str:
    if not isinstance(value, str) or not _ASPECT_RATIO_RE.fullmatch(value):
        raise ValidationError("aspect_ratio must use positive width:height")
    return value


def _positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f"{name} must be a positive integer")
    return value


def _non_negative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{name} must be a non-negative integer")
    return value


def _positive_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a positive number")
    if float(value) <= 0:
        raise ValidationError(f"{name} must be a positive number")
    return float(value)


def _title_safe_area(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValidationError("title_safe_area must be an object")
    if set(value) != {"left", "top", "right", "bottom"}:
        raise ValidationError("title_safe_area fields are invalid")
    for name, raw in value.items():
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValidationError(f"title_safe_area {name} must be a number")
        if not 0.0 <= float(raw) <= 1.0:
            raise ValidationError(
                f"title_safe_area {name} must be between 0 and 1"
            )
    if value["left"] >= value["right"] or value["top"] >= value["bottom"]:
        raise ValidationError("title_safe_area bounds are invalid")


def _timestamp(value: Any, name: str) -> str:
    _required_text(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{name} must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValidationError(f"{name} must include a timezone")
    return value
