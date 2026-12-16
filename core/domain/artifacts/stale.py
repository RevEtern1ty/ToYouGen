"""Describe why an artifact is out of date and which input changed."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from core.domain.artifacts.revision import ArtifactRef


class StaleReason(str, Enum):
    UPSTREAM_REVISION_CHANGED = "UPSTREAM_REVISION_CHANGED"
    PROMPT_REVISION_CHANGED = "PROMPT_REVISION_CHANGED"
    CONFIG_CHANGED = "CONFIG_CHANGED"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    MANUAL_EDIT = "MANUAL_EDIT"
    PROVIDER_CHANGED = "PROVIDER_CHANGED"
    MODEL_CHANGED = "MODEL_CHANGED"
    VALIDATION_OUTDATED = "VALIDATION_OUTDATED"
    CONTENT_QUALITY_OUTDATED = "CONTENT_QUALITY_OUTDATED"


@dataclass(frozen=True)
class StaleState:
    stale: bool
    reason: StaleReason | None = None
    source_artifact: ArtifactRef | None = None
    source_revision_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stale": self.stale,
            "reason": self.reason.value if self.reason is not None else None,
            "source_artifact": (
                self.source_artifact.to_dict()
                if self.source_artifact is not None
                else None
            ),
            "source_revision_id": self.source_revision_id,
        }


def stale_reason_from_metadata(
    metadata: dict[str, Any],
) -> StaleReason | None:
    value = metadata.get("stale_reason_code")
    if isinstance(value, str):
        try:
            return StaleReason(value)
        except ValueError:
            return None
    legacy = metadata.get("stale_reason")
    if legacy in {
        "upstream_changed",
        "approved_revision_changed",
        "active_revision_changed",
    }:
        return StaleReason.UPSTREAM_REVISION_CHANGED
    return None
