from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ArtifactWorkspaceDTO:
    artifact_ref: dict[str, Any]
    revision_count: int
    current_revision_id: str | None
    current_draft: dict[str, Any] | None
    approval: dict[str, Any] | None
    is_stale: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": dict(self.artifact_ref),
            "revision_count": self.revision_count,
            "current_revision_id": self.current_revision_id,
            "current_draft": self.current_draft,
            "approval": self.approval,
            "is_stale": self.is_stale,
        }


@dataclass(frozen=True)
class PromptWorkspaceDTO:
    stage: str
    revision_count: int
    current_revision_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage": self.stage,
            "revision_count": self.revision_count,
            "current_revision_id": self.current_revision_id,
        }


@dataclass(frozen=True)
class TopicWorkspaceDTO:
    topic: str
    status: str
    artifacts: list[ArtifactWorkspaceDTO] = field(default_factory=list)
    prompts: list[PromptWorkspaceDTO] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "status": self.status,
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "prompts": [prompt.to_dict() for prompt in self.prompts],
        }
