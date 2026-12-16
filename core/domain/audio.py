"""Describe voice profiles, pronunciation and narration assets."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Mapping

from exceptions.validation import ValidationError


AUDIO_SCHEMA_VERSION = 1
VOICE_PROVIDERS = frozenset({"mock", "manual", "elevenlabs"})
AUDIO_REVISION_SOURCES = frozenset(
    {"generated", "manual", "cache", "normalized"}
)
AUDIO_REVISION_STATES = frozenset({"generated", "draft"})
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class VoiceProfile:
    provider: str = "mock"
    model: str = "mock-narrator-v1"
    voice_id: str = "default"
    voice_name: str = "Default narrator"
    language: str = "en"
    output_format: str = "wav_44100"
    sample_rate_hz: int = 44100
    channels: int = 1
    speed: float = 1.0
    stability: float = 0.5
    similarity_boost: float = 0.75
    style: float = 0.0
    speaker_boost: bool = True
    normalize_loudness: bool = True
    loudness_target_lufs: float = -16.0
    true_peak_dbfs: float = -1.5
    trim_silence: bool = True

    def __post_init__(self) -> None:
        if self.provider not in VOICE_PROVIDERS:
            raise ValidationError(
                "voice provider must be mock, manual, or elevenlabs"
            )
        for value, name in (
            (self.model, "model"),
            (self.voice_id, "voice_id"),
            (self.voice_name, "voice_name"),
            (self.language, "language"),
            (self.output_format, "output_format"),
        ):
            _required_text(value, name)
        _bounded_int(self.sample_rate_hz, "sample_rate_hz", 8000, 192000)
        _bounded_int(self.channels, "channels", 1, 2)
        _bounded_number(self.speed, "speed", 0.5, 2.0)
        for value, name in (
            (self.stability, "stability"),
            (self.similarity_boost, "similarity_boost"),
            (self.style, "style"),
        ):
            _bounded_number(value, name, 0.0, 1.0)
        for value, name in (
            (self.speaker_boost, "speaker_boost"),
            (self.normalize_loudness, "normalize_loudness"),
            (self.trim_silence, "trim_silence"),
        ):
            if not isinstance(value, bool):
                raise ValidationError(f"{name} must be a boolean")
        _bounded_number(
            self.loudness_target_lufs,
            "loudness_target_lufs",
            -30.0,
            -8.0,
        )
        _bounded_number(
            self.true_peak_dbfs,
            "true_peak_dbfs",
            -6.0,
            -0.1,
        )

    @property
    def voice_settings(self) -> dict[str, Any]:
        return {
            "speed": self.speed,
            "stability": self.stability,
            "similarity_boost": self.similarity_boost,
            "style": self.style,
            "speaker_boost": self.speaker_boost,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "VoiceProfile":
        return cls(**_strict_kwargs(data, cls, "voice profile"))


@dataclass(frozen=True)
class PronunciationEntry:
    entry_id: str
    term: str
    replacement: str
    language: str
    notes: str = ""
    enabled: bool = True
    provider_alias: str | None = None

    def __post_init__(self) -> None:
        _safe_id(self.entry_id, "entry_id")
        _required_text(self.term, "term")
        _required_text(self.replacement, "replacement")
        _required_text(self.language, "language")
        if not isinstance(self.notes, str):
            raise ValidationError("notes must be a string")
        if not isinstance(self.enabled, bool):
            raise ValidationError("enabled must be a boolean")
        if self.provider_alias is not None:
            _required_text(self.provider_alias, "provider_alias")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PronunciationEntry":
        return cls(**_strict_kwargs(data, cls, "pronunciation entry"))


@dataclass(frozen=True)
class AudioGenerationRequest:
    topic: str
    final_script_revision_id: str
    scene_id: str
    scene_script_revision_id: str
    text: str
    effective_text: str
    profile: VoiceProfile
    previous_text: str | None = None
    next_text: str | None = None
    pronunciation_entry_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for value, name in (
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.scene_id, "scene_id"),
            (self.scene_script_revision_id, "scene_script_revision_id"),
        ):
            _safe_id(value, name)
        _required_text(self.text, "text")
        _required_text(self.effective_text, "effective_text")
        if not isinstance(self.profile, VoiceProfile):
            raise ValidationError("profile must be a VoiceProfile")
        for value, name in (
            (self.previous_text, "previous_text"),
            (self.next_text, "next_text"),
        ):
            if value is not None and not isinstance(value, str):
                raise ValidationError(f"{name} must be a string or null")
        if not isinstance(self.pronunciation_entry_ids, tuple):
            raise ValidationError("pronunciation_entry_ids must be a tuple")
        for entry_id in self.pronunciation_entry_ids:
            _safe_id(entry_id, "pronunciation entry ID")

    @property
    def text_sha256(self) -> str:
        return hashlib.sha256(self.effective_text.encode("utf-8")).hexdigest()

    @property
    def request_fingerprint(self) -> str:
        payload = {
            "effective_text": self.effective_text,
            "profile": self.profile.to_dict(),
            "pronunciation_entry_ids": list(self.pronunciation_entry_ids),
        }
        encoded = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "profile": self.profile.to_dict(),
            "text_sha256": self.text_sha256,
            "request_fingerprint": self.request_fingerprint,
        }


@dataclass(frozen=True)
class AudioRevision:
    audio_revision_id: str
    topic: str
    final_script_revision_id: str
    scene_id: str
    scene_script_revision_id: str
    text_sha256: str
    request_fingerprint: str
    provider: str
    model: str
    voice: str
    voice_settings: dict[str, Any]
    request_id: str | None
    duration_sec: float
    audio_format: str
    sample_rate_hz: int
    channels: int
    audio_sha256: str
    generation_time_sec: float
    cost_metadata: dict[str, Any]
    source_type: str
    state: str
    source_path: str
    alignment: dict[str, Any] | None
    created_at: str
    parent_audio_revision_id: str | None = None
    original_filename: str | None = None
    schema_version: int = AUDIO_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != AUDIO_SCHEMA_VERSION:
            raise ValidationError("unsupported audio revision schema_version")
        for value, name in (
            (self.audio_revision_id, "audio_revision_id"),
            (self.topic, "topic"),
            (self.final_script_revision_id, "final_script_revision_id"),
            (self.scene_id, "scene_id"),
            (self.scene_script_revision_id, "scene_script_revision_id"),
        ):
            _safe_id(value, name)
        _sha256(self.text_sha256, "text_sha256")
        _sha256(self.request_fingerprint, "request_fingerprint")
        _sha256(self.audio_sha256, "audio_sha256")
        for value, name in (
            (self.provider, "provider"),
            (self.model, "model"),
            (self.voice, "voice"),
            (self.audio_format, "audio_format"),
            (self.source_path, "source_path"),
        ):
            _required_text(value, name)
        if self.provider not in VOICE_PROVIDERS:
            raise ValidationError("audio revision provider is invalid")
        if self.source_type not in AUDIO_REVISION_SOURCES:
            raise ValidationError("audio revision source_type is invalid")
        if self.state not in AUDIO_REVISION_STATES:
            raise ValidationError("audio revision state is invalid")
        if self.request_id is not None:
            _required_text(self.request_id, "request_id")
        if self.parent_audio_revision_id is not None:
            _safe_id(
                self.parent_audio_revision_id,
                "parent_audio_revision_id",
            )
        if self.original_filename is not None:
            _required_text(self.original_filename, "original_filename")
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        _bounded_number(
            self.generation_time_sec,
            "generation_time_sec",
            0.0,
            86400.0,
        )
        _bounded_int(self.sample_rate_hz, "sample_rate_hz", 8000, 192000)
        _bounded_int(self.channels, "channels", 1, 2)
        if not isinstance(self.voice_settings, dict):
            raise ValidationError("voice_settings must be an object")
        if not isinstance(self.cost_metadata, dict):
            raise ValidationError("cost_metadata must be an object")
        if self.alignment is not None and not isinstance(self.alignment, dict):
            raise ValidationError("alignment must be an object or null")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AudioRevision":
        return cls(**_strict_kwargs(data, cls, "audio revision"))


@dataclass(frozen=True)
class AudioSegment:
    scene_id: str
    audio_revision_id: str
    text: str
    text_sha256: str
    start_sec: float
    end_sec: float
    duration_sec: float
    audio_path: str
    provider_alignment: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        _safe_id(self.scene_id, "scene_id")
        _safe_id(self.audio_revision_id, "audio_revision_id")
        _required_text(self.text, "text")
        _sha256(self.text_sha256, "text_sha256")
        _required_text(self.audio_path, "audio_path")
        _bounded_number(self.start_sec, "start_sec", 0.0, 86400.0)
        _bounded_number(self.end_sec, "end_sec", 0.001, 86400.0)
        _bounded_number(self.duration_sec, "duration_sec", 0.001, 86400.0)
        if self.end_sec < self.start_sec:
            raise ValidationError("segment end_sec must be >= start_sec")
        if abs((self.end_sec - self.start_sec) - self.duration_sec) > 0.01:
            raise ValidationError("segment duration does not match start/end")
        if self.provider_alignment is not None and not isinstance(
            self.provider_alignment,
            dict,
        ):
            raise ValidationError("provider_alignment must be an object or null")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AudioManifest:
    topic: str
    final_script_revision_id: str
    segments: tuple[AudioSegment, ...]
    total_duration_sec: float
    output_format: str
    sample_rate_hz: int
    channels: int
    concatenated_path: str | None
    concatenated_sha256: str | None
    created_at: str
    manifest_id: str
    schema_version: int = AUDIO_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != AUDIO_SCHEMA_VERSION:
            raise ValidationError("unsupported audio manifest schema_version")
        _safe_id(self.topic, "topic")
        _safe_id(self.final_script_revision_id, "final_script_revision_id")
        _safe_id(self.manifest_id, "manifest_id")
        if not isinstance(self.segments, tuple):
            raise ValidationError("segments must be a tuple")
        if len({item.scene_id for item in self.segments}) != len(self.segments):
            raise ValidationError("audio manifest scene IDs must be unique")
        _bounded_number(
            self.total_duration_sec,
            "total_duration_sec",
            0.0,
            86400.0,
        )
        _required_text(self.output_format, "output_format")
        _bounded_int(self.sample_rate_hz, "sample_rate_hz", 8000, 192000)
        _bounded_int(self.channels, "channels", 1, 2)
        if (self.concatenated_path is None) != (
            self.concatenated_sha256 is None
        ):
            raise ValidationError(
                "concatenated_path and checksum must both be set or null"
            )
        if self.concatenated_path is not None:
            _required_text(self.concatenated_path, "concatenated_path")
            _sha256(self.concatenated_sha256, "concatenated_sha256")
        _timestamp(self.created_at, "created_at")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "segments": [segment.to_dict() for segment in self.segments],
        }


@dataclass(frozen=True)
class AudioValidationReport:
    audio_revision_id: str
    audio_sha256: str
    status: str
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    metrics: dict[str, Any]
    validator_version: str
    created_at: str
    schema_version: int = AUDIO_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != AUDIO_SCHEMA_VERSION:
            raise ValidationError(
                "unsupported audio validation schema_version"
            )
        _safe_id(self.audio_revision_id, "audio_revision_id")
        _sha256(self.audio_sha256, "audio_sha256")
        if self.status not in {"passed", "warning", "failed"}:
            raise ValidationError("audio validation status is invalid")
        if not isinstance(self.valid, bool):
            raise ValidationError("valid must be a boolean")
        if self.valid != (self.status != "failed"):
            raise ValidationError("audio validation valid/status mismatch")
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


def _strict_kwargs(
    data: Mapping[str, Any],
    model_type: type,
    label: str,
) -> dict[str, Any]:
    if not isinstance(data, Mapping):
        raise ValidationError(f"{label} must be an object")
    allowed = set(model_type.__dataclass_fields__)
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )
    return dict(data)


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
        raise ValidationError(
            f"{name} must be between {minimum} and {maximum}"
        )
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
        raise ValidationError(
            f"{name} must be between {minimum} and {maximum}"
        )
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
