"""Define render profiles, requests, timelines and results."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Mapping

from exceptions.validation import ValidationError


RENDER_SCHEMA_VERSION = 1
RENDER_JOB_STATES = frozenset(
    {"queued", "running", "cancelling", "cancelled", "failed", "succeeded"}
)
MOTION_PRESETS = frozenset({"static", "slow_zoom", "slow_pan"})
TRANSITIONS = frozenset({"none", "crossfade"})
MEDIA_TYPES = frozenset({"image", "video", "placeholder"})
SUBTITLE_SOURCES = frozenset({"provider_alignment", "scene_duration"})
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class RenderProfile:
    profile_id: str = "youtube_1080p"
    width: int = 1920
    height: int = 1080
    fps: float = 30.0
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    pixel_format: str = "yuv420p"
    preset: str = "medium"
    crf: int = 20
    audio_bitrate_kbps: int = 192
    audio_sample_rate_hz: int = 48000
    audio_channels: int = 2

    def __post_init__(self) -> None:
        _safe_id(self.profile_id, "profile_id")
        _bounded_int(self.width, "width", 64, 7680)
        _bounded_int(self.height, "height", 64, 7680)
        _bounded_number(self.fps, "fps", 1.0, 120.0)
        for value, name in (
            (self.video_codec, "video_codec"),
            (self.audio_codec, "audio_codec"),
            (self.pixel_format, "pixel_format"),
            (self.preset, "preset"),
        ):
            _required_text(value, name)
        _bounded_int(self.crf, "crf", 0, 51)
        _bounded_int(
            self.audio_bitrate_kbps,
            "audio_bitrate_kbps",
            32,
            512,
        )
        _bounded_int(
            self.audio_sample_rate_hz,
            "audio_sample_rate_hz",
            8000,
            192000,
        )
        _bounded_int(self.audio_channels, "audio_channels", 1, 2)

    @property
    def aspect_ratio(self) -> str:
        divisor = _greatest_common_divisor(self.width, self.height)
        return f"{self.width // divisor}:{self.height // divisor}"

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "aspect_ratio": self.aspect_ratio}

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "RenderProfile":
        data = _strict_kwargs(value, cls, "render profile")
        data.pop("aspect_ratio", None)
        return cls(**data)


@dataclass(frozen=True)
class RenderRequest:
    topic: str
    profile: RenderProfile = field(default_factory=RenderProfile)
    motion_preset: str = "static"
    transition: str = "none"
    transition_duration_sec: float = 0.35
    placeholder_mode: bool = False
    burn_subtitles: bool = False
    embed_subtitle_track: bool = True
    background_music_path: str | None = None
    music_volume: float = 0.12
    ducking_db: float = -12.0
    audio_fade_sec: float = 0.5
    requested_at: str | None = None

    def __post_init__(self) -> None:
        _safe_id(self.topic, "topic")
        if not isinstance(self.profile, RenderProfile):
            raise ValidationError("profile must be a RenderProfile")
        if self.motion_preset not in MOTION_PRESETS:
            raise ValidationError("motion_preset is invalid")
        if self.transition not in TRANSITIONS:
            raise ValidationError("transition is invalid")
        _bounded_number(
            self.transition_duration_sec,
            "transition_duration_sec",
            0.0,
            3.0,
        )
        for value, name in (
            (self.placeholder_mode, "placeholder_mode"),
            (self.burn_subtitles, "burn_subtitles"),
            (self.embed_subtitle_track, "embed_subtitle_track"),
        ):
            if not isinstance(value, bool):
                raise ValidationError(f"{name} must be a boolean")
        if self.background_music_path is not None:
            _required_text(self.background_music_path, "background_music_path")
        _bounded_number(self.music_volume, "music_volume", 0.0, 1.0)
        _bounded_number(self.ducking_db, "ducking_db", -40.0, 0.0)
        _bounded_number(self.audio_fade_sec, "audio_fade_sec", 0.0, 10.0)
        if self.requested_at is not None:
            _timestamp(self.requested_at, "requested_at")

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "profile": self.profile.to_dict()}

    def fingerprint_payload(self) -> dict[str, Any]:
        value = self.to_dict()
        value.pop("requested_at", None)
        return value

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "RenderRequest":
        data = _strict_kwargs(value, cls, "render request")
        profile = data.get("profile", {})
        data["profile"] = (
            profile
            if isinstance(profile, RenderProfile)
            else RenderProfile.from_dict(profile)
        )
        return cls(**data)


@dataclass(frozen=True)
class SubtitleSegment:
    sequence: int
    scene_id: str
    start_sec: float
    end_sec: float
    text: str
    text_sha256: str
    timing_source: str

    def __post_init__(self) -> None:
        _bounded_int(self.sequence, "sequence", 1, 1_000_000)
        _safe_id(self.scene_id, "scene_id")
        _bounded_number(self.start_sec, "start_sec", 0.0, 86400.0)
        _bounded_number(self.end_sec, "end_sec", 0.001, 86400.0)
        if self.end_sec <= self.start_sec:
            raise ValidationError("subtitle end_sec must be greater than start_sec")
        _required_text(self.text, "text")
        _sha256(self.text_sha256, "text_sha256")
        if self.timing_source not in SUBTITLE_SOURCES:
            raise ValidationError("subtitle timing_source is invalid")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VisualAllocation:
    slot_kind: str
    media_type: str
    asset_revision_id: str | None
    content_sha256: str
    source_path: str | None
    start_sec: float
    end_sec: float
    duration_sec: float
    effect: str

    def __post_init__(self) -> None:
        _required_text(self.slot_kind, "slot_kind")
        if self.media_type not in MEDIA_TYPES:
            raise ValidationError("visual allocation media_type is invalid")
        if self.asset_revision_id is not None:
            _safe_id(self.asset_revision_id, "asset_revision_id")
        if self.media_type == "placeholder":
            if self.asset_revision_id is not None or self.source_path is not None:
                raise ValidationError("placeholder cannot reference an asset file")
        else:
            if self.asset_revision_id is None:
                raise ValidationError("visual allocation requires an asset revision")
            _required_text(self.source_path, "source_path")
        _sha256(self.content_sha256, "content_sha256")
        _bounded_number(self.start_sec, "start_sec", 0.0, 86400.0)
        _bounded_number(self.end_sec, "end_sec", 0.001, 86400.0)
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        if self.end_sec <= self.start_sec:
            raise ValidationError("visual end_sec must be greater than start_sec")
        if abs((self.end_sec - self.start_sec) - self.duration_sec) > 0.01:
            raise ValidationError("visual duration does not match start/end")
        if self.effect not in MOTION_PRESETS:
            raise ValidationError("visual effect is invalid")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SceneRenderPlan:
    scene_id: str
    scene_revision_id: str
    scene_script_revision_id: str
    audio_revision_id: str
    audio_sha256: str
    audio_path: str
    start_sec: float
    end_sec: float
    target_duration_sec: float
    visual_allocations: tuple[VisualAllocation, ...]
    subtitle_segments: tuple[SubtitleSegment, ...]
    transition: str
    transition_duration_sec: float

    def __post_init__(self) -> None:
        for value, name in (
            (self.scene_id, "scene_id"),
            (self.scene_revision_id, "scene_revision_id"),
            (self.scene_script_revision_id, "scene_script_revision_id"),
            (self.audio_revision_id, "audio_revision_id"),
        ):
            _safe_id(value, name)
        _sha256(self.audio_sha256, "audio_sha256")
        _required_text(self.audio_path, "audio_path")
        _bounded_number(self.start_sec, "start_sec", 0.0, 86400.0)
        _bounded_number(self.end_sec, "end_sec", 0.001, 86400.0)
        _bounded_number(
            self.target_duration_sec,
            "target_duration_sec",
            0.001,
            86400.0,
        )
        if self.end_sec <= self.start_sec:
            raise ValidationError("scene end_sec must be greater than start_sec")
        if abs((self.end_sec - self.start_sec) - self.target_duration_sec) > 0.01:
            raise ValidationError("scene duration does not match start/end")
        if not isinstance(self.visual_allocations, tuple) or not self.visual_allocations:
            raise ValidationError("scene must have at least one visual allocation")
        if not isinstance(self.subtitle_segments, tuple) or not self.subtitle_segments:
            raise ValidationError("scene must have at least one subtitle segment")
        if self.transition not in TRANSITIONS:
            raise ValidationError("scene transition is invalid")
        _bounded_number(
            self.transition_duration_sec,
            "transition_duration_sec",
            0.0,
            3.0,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "visual_allocations": [
                item.to_dict() for item in self.visual_allocations
            ],
            "subtitle_segments": [
                item.to_dict() for item in self.subtitle_segments
            ],
        }


@dataclass(frozen=True)
class RenderPlan:
    topic: str
    final_script_revision_id: str
    scene_plan_revision_id: str
    request: RenderRequest
    scenes: tuple[SceneRenderPlan, ...]
    total_duration_sec: float
    created_at: str
    effective_render_spec: Mapping[str, Any] | None = None
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported render plan schema_version")
        _safe_id(self.topic, "topic")
        _safe_id(self.final_script_revision_id, "final_script_revision_id")
        _safe_id(self.scene_plan_revision_id, "scene_plan_revision_id")
        if not isinstance(self.request, RenderRequest):
            raise ValidationError("request must be a RenderRequest")
        if self.request.topic != self.topic:
            raise ValidationError("render plan topic does not match request")
        if not isinstance(self.scenes, tuple) or not self.scenes:
            raise ValidationError("render plan must contain scenes")
        if len({scene.scene_id for scene in self.scenes}) != len(self.scenes):
            raise ValidationError("render plan scene IDs must be unique")
        _bounded_number(
            self.total_duration_sec,
            "total_duration_sec",
            0.001,
            86400.0,
        )
        if abs(self.scenes[-1].end_sec - self.total_duration_sec) > 0.01:
            raise ValidationError("render plan total duration is inconsistent")
        _timestamp(self.created_at, "created_at")
        if self.effective_render_spec is not None:
            _production_spec(
                self.effective_render_spec,
                "effective_render_spec",
                self.topic,
            )

    @property
    def plan_sha256(self) -> str:
        encoded = json.dumps(
            self.fingerprint_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def plan_id(self) -> str:
        return f"render_plan_{self.plan_sha256[:20]}"

    def fingerprint_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic": self.topic,
            "final_script_revision_id": self.final_script_revision_id,
            "scene_plan_revision_id": self.scene_plan_revision_id,
            "request": self.request.fingerprint_payload(),
            "scenes": [scene.to_dict() for scene in self.scenes],
            "total_duration_sec": self.total_duration_sec,
            "effective_render_spec": (
                dict(self.effective_render_spec)
                if self.effective_render_spec is not None
                else None
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.fingerprint_payload(),
            "plan_id": self.plan_id,
            "plan_sha256": self.plan_sha256,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class RenderJob:
    job_id: str
    topic: str
    plan_id: str
    plan_sha256: str
    status: str
    progress: float
    current_stage: str | None
    completed_stages: tuple[str, ...]
    cancellation_requested: bool
    log_path: str
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None
    error: str | None = None
    rendered_video_revision_id: str | None = None
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported render job schema_version")
        for value, name in (
            (self.job_id, "job_id"),
            (self.topic, "topic"),
            (self.plan_id, "plan_id"),
        ):
            _safe_id(value, name)
        _sha256(self.plan_sha256, "plan_sha256")
        if self.status not in RENDER_JOB_STATES:
            raise ValidationError("render job status is invalid")
        _bounded_number(self.progress, "progress", 0.0, 1.0)
        if self.current_stage is not None:
            _required_text(self.current_stage, "current_stage")
        if not isinstance(self.completed_stages, tuple):
            raise ValidationError("completed_stages must be a tuple")
        if not isinstance(self.cancellation_requested, bool):
            raise ValidationError("cancellation_requested must be a boolean")
        _required_text(self.log_path, "log_path")
        _timestamp(self.created_at, "created_at")
        for value, name in (
            (self.started_at, "started_at"),
            (self.completed_at, "completed_at"),
        ):
            if value is not None:
                _timestamp(value, name)
        if self.error is not None and not isinstance(self.error, str):
            raise ValidationError("error must be a string or null")
        if self.rendered_video_revision_id is not None:
            _safe_id(
                self.rendered_video_revision_id,
                "rendered_video_revision_id",
            )

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "completed_stages": list(self.completed_stages)}


@dataclass(frozen=True)
class RenderManifest:
    manifest_id: str
    topic: str
    plan_id: str
    plan_sha256: str
    final_script_revision_id: str
    scene_revision_ids: dict[str, str]
    scene_script_revision_ids: dict[str, str]
    audio_revision_ids: dict[str, str]
    visual_revision_ids: dict[str, tuple[str, ...]]
    profile: RenderProfile
    ffmpeg_version: str
    commands: tuple[tuple[str, ...], ...]
    stage_timings_sec: dict[str, float]
    temporary_files: tuple[str, ...]
    output_path: str
    output_sha256: str
    duration_sec: float
    width: int
    height: int
    frame_rate: float
    video_codec: str
    audio_codec: str
    output_size_bytes: int
    validation_state: str
    subtitle_revision_id: str
    rendered_video_revision_id: str
    exit_code: int
    status: str
    created_at: str
    completed_at: str
    effective_project_spec: Mapping[str, Any] | None = None
    effective_render_spec: Mapping[str, Any] | None = None
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported render manifest schema_version")
        for value, name in (
            (self.manifest_id, "manifest_id"),
            (self.topic, "topic"),
            (self.plan_id, "plan_id"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.subtitle_revision_id, "subtitle_revision_id"),
            (self.rendered_video_revision_id, "rendered_video_revision_id"),
        ):
            _safe_id(value, name)
        _sha256(self.plan_sha256, "plan_sha256")
        _sha256(self.output_sha256, "output_sha256")
        if not isinstance(self.profile, RenderProfile):
            raise ValidationError("profile must be a RenderProfile")
        _required_text(self.ffmpeg_version, "ffmpeg_version")
        if not isinstance(self.commands, tuple) or not all(
            isinstance(command, tuple)
            and command
            and all(isinstance(argument, str) and argument for argument in command)
            for command in self.commands
        ):
            raise ValidationError("commands must be non-empty argument arrays")
        _required_text(self.output_path, "output_path")
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        _bounded_int(self.width, "width", 1, 7680)
        _bounded_int(self.height, "height", 1, 7680)
        _bounded_number(self.frame_rate, "frame_rate", 0.001, 240.0)
        _required_text(self.video_codec, "video_codec")
        _required_text(self.audio_codec, "audio_codec")
        _bounded_int(
            self.output_size_bytes,
            "output_size_bytes",
            1,
            1_000_000_000_000,
        )
        if self.validation_state not in {
            "pending",
            "passed",
            "warning",
            "failed",
        }:
            raise ValidationError("validation_state is invalid")
        if isinstance(self.exit_code, bool) or not isinstance(self.exit_code, int):
            raise ValidationError("exit_code must be an integer")
        if self.status not in {"succeeded", "failed", "cancelled"}:
            raise ValidationError("render manifest status is invalid")
        _timestamp(self.created_at, "created_at")
        _timestamp(self.completed_at, "completed_at")
        if self.effective_project_spec is not None:
            _production_spec(
                self.effective_project_spec,
                "effective_project_spec",
                self.topic,
            )
        if self.effective_render_spec is not None:
            _production_spec(
                self.effective_render_spec,
                "effective_render_spec",
                self.topic,
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "profile": self.profile.to_dict(),
            "visual_revision_ids": {
                key: list(value) for key, value in self.visual_revision_ids.items()
            },
            "commands": [list(command) for command in self.commands],
            "temporary_files": list(self.temporary_files),
        }


@dataclass(frozen=True)
class RenderedVideoRevision:
    video_revision_id: str
    topic: str
    manifest_id: str
    plan_sha256: str
    final_script_revision_id: str
    scene_revision_ids: dict[str, str]
    scene_script_revision_ids: dict[str, str]
    audio_revision_ids: dict[str, str]
    visual_revision_ids: dict[str, tuple[str, ...]]
    profile: RenderProfile
    ffmpeg_version: str
    command_manifest_path: str
    output_path: str
    output_sha256: str
    duration_sec: float
    width: int
    height: int
    frame_rate: float
    video_codec: str
    audio_codec: str
    output_size_bytes: int
    validation_state: str
    created_at: str
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported video revision schema_version")
        for value, name in (
            (self.video_revision_id, "video_revision_id"),
            (self.topic, "topic"),
            (self.manifest_id, "manifest_id"),
            (self.final_script_revision_id, "final_script_revision_id"),
        ):
            _safe_id(value, name)
        _sha256(self.plan_sha256, "plan_sha256")
        _sha256(self.output_sha256, "output_sha256")
        if not isinstance(self.profile, RenderProfile):
            raise ValidationError("profile must be a RenderProfile")
        for value, name in (
            (self.ffmpeg_version, "ffmpeg_version"),
            (self.command_manifest_path, "command_manifest_path"),
            (self.output_path, "output_path"),
            (self.video_codec, "video_codec"),
            (self.audio_codec, "audio_codec"),
        ):
            _required_text(value, name)
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        _bounded_int(self.width, "width", 1, 7680)
        _bounded_int(self.height, "height", 1, 7680)
        _bounded_number(self.frame_rate, "frame_rate", 0.001, 240.0)
        _bounded_int(
            self.output_size_bytes,
            "output_size_bytes",
            1,
            1_000_000_000_000,
        )
        if self.validation_state not in {"pending", "passed", "warning", "failed"}:
            raise ValidationError("validation_state is invalid")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "profile": self.profile.to_dict(),
            "visual_revision_ids": {
                key: list(value) for key, value in self.visual_revision_ids.items()
            },
        }


@dataclass(frozen=True)
class SubtitleRevision:
    subtitle_revision_id: str
    topic: str
    final_script_revision_id: str
    scene_script_revision_ids: dict[str, str]
    segments: tuple[SubtitleSegment, ...]
    subtitle_format: str
    source_path: str
    content_sha256: str
    duration_sec: float
    created_at: str
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported subtitle revision schema_version")
        for value, name in (
            (self.subtitle_revision_id, "subtitle_revision_id"),
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
        ):
            _safe_id(value, name)
        if not isinstance(self.segments, tuple) or not self.segments:
            raise ValidationError("subtitle revision must contain segments")
        _required_text(self.subtitle_format, "subtitle_format")
        if self.subtitle_format != "srt":
            raise ValidationError("subtitle_format must be srt")
        _required_text(self.source_path, "source_path")
        _sha256(self.content_sha256, "content_sha256")
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "segments": [segment.to_dict() for segment in self.segments],
        }


@dataclass(frozen=True)
class MediaValidationReport:
    video_revision_id: str
    output_sha256: str
    status: str
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    checks: dict[str, bool]
    metrics: dict[str, Any]
    ffprobe_version: str
    subtitle_revision_id: str
    created_at: str
    schema_version: int = RENDER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != RENDER_SCHEMA_VERSION:
            raise ValidationError("unsupported media validation schema_version")
        _safe_id(self.video_revision_id, "video_revision_id")
        _sha256(self.output_sha256, "output_sha256")
        if self.status not in {"passed", "warning", "failed"}:
            raise ValidationError("media validation status is invalid")
        if not isinstance(self.valid, bool):
            raise ValidationError("valid must be a boolean")
        if self.valid != (self.status != "failed"):
            raise ValidationError("media validation valid/status mismatch")
        for value, name in ((self.errors, "errors"), (self.warnings, "warnings")):
            if not isinstance(value, tuple) or not all(
                isinstance(item, str) and item for item in value
            ):
                raise ValidationError(f"{name} must be a tuple of strings")
        if not isinstance(self.checks, dict) or not all(
            isinstance(key, str) and isinstance(value, bool)
            for key, value in self.checks.items()
        ):
            raise ValidationError("checks must map strings to booleans")
        if not isinstance(self.metrics, dict):
            raise ValidationError("metrics must be an object")
        _required_text(self.ffprobe_version, "ffprobe_version")
        _safe_id(self.subtitle_revision_id, "subtitle_revision_id")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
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
        raise ValidationError(f"unknown {label} fields: {', '.join(unknown)}")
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


def _bounded_int(value: Any, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{name} must be an integer")
    if not minimum <= value <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}")
    return value


def _bounded_number(
    value: Any,
    name: str,
    minimum: float,
    maximum: float,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"{name} must be a number")
    if not minimum <= float(value) <= maximum:
        raise ValidationError(f"{name} must be between {minimum} and {maximum}")
    return float(value)


def _timestamp(value: Any, name: str) -> str:
    _required_text(value, name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(f"{name} must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise ValidationError(f"{name} must include a timezone")
    return value


def _production_spec(
    value: Mapping[str, Any],
    name: str,
    topic: str,
) -> None:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{name} must be an object")
    if value.get("schema_version") != 1:
        raise ValidationError(f"{name} schema is unsupported")
    if value.get("topic_id") != topic:
        raise ValidationError(f"{name} topic does not match render topic")
    digest = _sha256(value.get("spec_sha256"), f"{name}.spec_sha256")
    try:
        encoded = json.dumps(
            {key: item for key, item in value.items() if key != "spec_sha256"},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{name} must be JSON serializable") from exc
    if hashlib.sha256(encoded).hexdigest() != digest:
        raise ValidationError(f"{name} checksum is invalid")


def _greatest_common_divisor(left: int, right: int) -> int:
    while right:
        left, right = right, left % right
    return left
