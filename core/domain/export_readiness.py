"""Model export blockers, readiness results and explicit quality overrides."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from exceptions.validation import ValidationError


EXPORT_READINESS_SCHEMA_VERSION = 1
QUALITY_OVERRIDE_SCHEMA_VERSION = 1
READINESS_STATES = frozenset({"NOT_READY", "READY_WITH_WARNINGS", "READY"})


@dataclass(frozen=True)
class ReadinessBlocker:
    code: str
    stage: str
    severity: str
    message: str
    remediation: str
    artifact_kind: str
    artifact_id: str
    revision_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class QualityOverride:
    reason: str
    operator_id: str
    created_at: str
    blocker_codes: tuple[str, ...]
    revision_id: str
    scope: str | None = None
    expires_at: str | None = None
    schema_version: int = QUALITY_OVERRIDE_SCHEMA_VERSION

    @property
    def override_id(self) -> str:
        payload = json.dumps(
            asdict(self),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return "quality_override_" + hashlib.sha256(payload).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        return {"override_id": self.override_id, **asdict(self)}

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        *,
        expected_revision_id: str,
        allowed_blocker_codes: set[str],
        now: datetime | None = None,
    ) -> "QualityOverride":
        if not isinstance(data, dict):
            raise ValidationError("quality_override must be an object")
        allowed_fields = {
            "schema_version",
            "reason",
            "operator_id",
            "created_at",
            "blocker_codes",
            "revision_id",
            "scope",
            "expires_at",
        }
        unknown = sorted(set(data) - allowed_fields)
        if unknown:
            raise ValidationError(
                "quality_override contains unknown fields: " + ", ".join(unknown)
            )
        if data.get("schema_version") != QUALITY_OVERRIDE_SCHEMA_VERSION:
            raise ValidationError("quality_override schema_version is unsupported")
        for field in ("reason", "operator_id", "created_at", "revision_id"):
            value = data.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValidationError(
                    f"quality_override {field} must be a non-empty string"
                )
        if len(data["reason"].strip()) < 8:
            raise ValidationError("quality_override reason is too short")
        if data["revision_id"] != expected_revision_id:
            raise ValidationError(
                "quality_override revision_id does not match the approved script"
            )
        blocker_codes = data.get("blocker_codes")
        if not isinstance(blocker_codes, list) or not blocker_codes or not all(
            isinstance(value, str) and value.strip() for value in blocker_codes
        ):
            raise ValidationError(
                "quality_override blocker_codes must be a non-empty list of strings"
            )
        if len(blocker_codes) != len(set(blocker_codes)):
            raise ValidationError("quality_override blocker_codes must be unique")
        requested_codes = set(blocker_codes)
        if requested_codes != allowed_blocker_codes:
            raise ValidationError(
                "quality_override must identify every and only the current "
                "overrideable blocker code"
            )
        scope = data.get("scope")
        expires_at = data.get("expires_at")
        if scope is None and expires_at is None:
            raise ValidationError(
                "quality_override requires either scope or expires_at"
            )
        if scope is not None and scope not in {"single_export", "revision"}:
            raise ValidationError(
                "quality_override scope must be single_export or revision"
            )
        current = now or datetime.now(timezone.utc)
        created = _utc_timestamp(data["created_at"], "created_at")
        if created > current:
            raise ValidationError("quality_override created_at cannot be in the future")
        if expires_at is not None:
            if not isinstance(expires_at, str) or not expires_at.strip():
                raise ValidationError(
                    "quality_override expires_at must be a UTC timestamp"
                )
            expires = _utc_timestamp(expires_at, "expires_at")
            if expires <= current or expires <= created:
                raise ValidationError("quality_override has expired")
        return cls(
            schema_version=QUALITY_OVERRIDE_SCHEMA_VERSION,
            reason=data["reason"].strip(),
            operator_id=data["operator_id"].strip(),
            created_at=data["created_at"],
            blocker_codes=tuple(blocker_codes),
            revision_id=expected_revision_id,
            scope=scope,
            expires_at=expires_at,
        )


@dataclass(frozen=True)
class ExportReadinessContract:
    topic_id: str
    status: str
    checks: tuple[dict[str, Any], ...]
    blockers: tuple[ReadinessBlocker, ...]
    approved_warning_codes: tuple[str, ...] = ()
    quality_gate_state: str = "blocked"
    quality_override: QualityOverride | None = None
    schema_version: int = EXPORT_READINESS_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.status not in READINESS_STATES:
            raise ValidationError("export readiness status is invalid")

    def to_dict(self) -> dict[str, Any]:
        blockers = [item.to_dict() for item in self.blockers]
        required = [item for item in blockers if item["severity"] == "error"]
        warnings = [item for item in blockers if item["severity"] == "warning"]
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "status": self.status,
            "quality_gate_state": self.quality_gate_state,
            "checks": [dict(item) for item in self.checks],
            "blockers": blockers,
            "missing_required": [item["code"] for item in required],
            "warnings": [item["code"] for item in warnings],
            "approved_warning_codes": list(self.approved_warning_codes),
            "quality_override": (
                self.quality_override.to_dict() if self.quality_override else None
            ),
        }


class ExportReadinessError(ValidationError):
    def __init__(self, contract: ExportReadinessContract, message: str) -> None:
        super().__init__(message)
        self.contract = contract


def _utc_timestamp(value: str, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValidationError(
            f"quality_override {field} must be an ISO-8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValidationError(f"quality_override {field} must use UTC")
    return parsed
