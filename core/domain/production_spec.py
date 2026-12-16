"""Capture the resolved settings used for project and render operations."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from core.domain.config.generation_config import GenerationConfig
from core.domain.rendering import RenderRequest
from exceptions.validation import ValidationError


PRODUCTION_SPEC_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class EffectiveProjectSpec:
    topic_id: str
    config: Mapping[str, Any]
    schema_version: int = PRODUCTION_SPEC_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_SPEC_SCHEMA_VERSION:
            raise ValidationError("unsupported effective project spec schema")
        if not isinstance(self.topic_id, str) or not self.topic_id:
            raise ValidationError("effective project spec topic_id is required")
        _canonical_mapping(self.config, "effective project config")

    @classmethod
    def from_config(
        cls,
        topic_id: str,
        config: GenerationConfig,
    ) -> "EffectiveProjectSpec":
        config.validate()
        return cls(topic_id=topic_id, config=asdict(config))

    @property
    def spec_sha256(self) -> str:
        return _sha256(self.fingerprint_payload())

    def fingerprint_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "config": _canonical_mapping(
                self.config,
                "effective project config",
            ),
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.fingerprint_payload(), "spec_sha256": self.spec_sha256}


@dataclass(frozen=True)
class EffectiveRenderSpec:
    topic_id: str
    project_spec_sha256: str
    request: Mapping[str, Any]
    max_duration_sec: int
    schema_version: int = PRODUCTION_SPEC_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_SPEC_SCHEMA_VERSION:
            raise ValidationError("unsupported effective render spec schema")
        if not isinstance(self.topic_id, str) or not self.topic_id:
            raise ValidationError("effective render spec topic_id is required")
        _require_sha256(self.project_spec_sha256, "project_spec_sha256")
        _canonical_mapping(self.request, "effective render request")
        if (
            isinstance(self.max_duration_sec, bool)
            or not isinstance(self.max_duration_sec, int)
            or self.max_duration_sec <= 0
        ):
            raise ValidationError("max_duration_sec must be a positive integer")

    @classmethod
    def from_request(
        cls,
        project_spec: EffectiveProjectSpec,
        request: RenderRequest,
        *,
        max_duration_sec: int,
    ) -> "EffectiveRenderSpec":
        return cls(
            topic_id=project_spec.topic_id,
            project_spec_sha256=project_spec.spec_sha256,
            request=request.fingerprint_payload(),
            max_duration_sec=max_duration_sec,
        )

    @property
    def spec_sha256(self) -> str:
        return _sha256(self.fingerprint_payload())

    def fingerprint_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "project_spec_sha256": self.project_spec_sha256,
            "request": _canonical_mapping(
                self.request,
                "effective render request",
            ),
            "max_duration_sec": self.max_duration_sec,
        }

    def to_dict(self) -> dict[str, Any]:
        return {**self.fingerprint_payload(), "spec_sha256": self.spec_sha256}


def _canonical_mapping(value: Mapping[str, Any], label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValidationError(f"{label} must be an object")
    try:
        encoded = json.dumps(
            dict(value),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        decoded = json.loads(encoded)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{label} must be JSON serializable") from exc
    if not isinstance(decoded, dict):
        raise ValidationError(f"{label} must be an object")
    return decoded


def _sha256(value: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        dict(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _require_sha256(value: str, label: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValidationError(f"{label} must be a lowercase SHA-256")
