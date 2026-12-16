"""Define the revision and scene summaries returned to workspace clients."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping

from core.domain.artifacts.approval import ApprovalPointer
from core.domain.artifacts.draft import ArtifactDraft
from core.domain.artifacts.revision import ArtifactRef, ArtifactRevision
from exceptions.validation import ValidationError


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class RevisionSummaryDTO:
    revision_id: str
    parent_revision_id: str | None
    content_sha256: str
    source: str
    status: str
    created_at: str
    generation_run_id: str | None = None
    prompt_revision_id: str | None = None

    @classmethod
    def from_revision(
        cls,
        revision: ArtifactRevision,
    ) -> "RevisionSummaryDTO":
        return cls(
            revision_id=revision.revision_id,
            parent_revision_id=revision.parent_revision_id,
            content_sha256=revision.content_sha256,
            source=revision.source.value,
            status=revision.status.value,
            created_at=revision.created_at,
            generation_run_id=revision.generation_run_id,
            prompt_revision_id=revision.prompt_revision_id,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "parent_revision_id": self.parent_revision_id,
            "content_sha256": self.content_sha256,
            "source": self.source,
            "status": self.status,
            "created_at": self.created_at,
            "generation_run_id": self.generation_run_id,
            "prompt_revision_id": self.prompt_revision_id,
        }


@dataclass(frozen=True)
class ArtifactSummaryDTO:
    artifact_kind: str
    artifact_id: str
    available: bool
    active_source: str
    active_target_id: str | None
    content_sha256: str | None
    revision_count: int
    draft_exists: bool
    draft_content_sha256: str | None
    draft_validation_state: str | None
    draft_stale: bool
    draft_stale_reason: str | None
    draft_stale_source_revision_id: str | None
    approved_revision_id: str | None
    approved_content_sha256: str | None
    approval_stale: bool
    approval_stale_reason: str | None
    approval_stale_source_revision_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_kind": self.artifact_kind,
            "artifact_id": self.artifact_id,
            "available": self.available,
            "active_source": self.active_source,
            "active_target_id": self.active_target_id,
            "content_sha256": self.content_sha256,
            "revision_count": self.revision_count,
            "draft_exists": self.draft_exists,
            "draft_content_sha256": self.draft_content_sha256,
            "draft_validation_state": self.draft_validation_state,
            "draft_stale": self.draft_stale,
            "draft_stale_reason": self.draft_stale_reason,
            "draft_stale_source_revision_id": (
                self.draft_stale_source_revision_id
            ),
            "approved_revision_id": self.approved_revision_id,
            "approved_content_sha256": self.approved_content_sha256,
            "approval_stale": self.approval_stale,
            "approval_stale_reason": self.approval_stale_reason,
            "approval_stale_source_revision_id": (
                self.approval_stale_source_revision_id
            ),
        }


@dataclass(frozen=True)
class OutlineDTO:
    topic_id: str
    outline: dict[str, Any] | None
    summary: ArtifactSummaryDTO

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "outline": self.outline,
            "summary": self.summary.to_dict(),
        }


@dataclass(frozen=True)
class SceneDTO:
    topic_id: str
    scene_id: str
    scene: dict[str, Any] | None
    summary: ArtifactSummaryDTO
    soft_deleted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "scene_id": self.scene_id,
            "scene": self.scene,
            "summary": self.summary.to_dict(),
            "soft_deleted": self.soft_deleted,
        }


@dataclass(frozen=True)
class SceneListDTO:
    topic_id: str
    scenes: tuple[SceneDTO, ...]
    scene_plan_summary: ArtifactSummaryDTO
    scene_plan_content_sha256: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "scenes": [scene.to_dict() for scene in self.scenes],
            "scene_plan_summary": self.scene_plan_summary.to_dict(),
            "scene_plan_content_sha256": self.scene_plan_content_sha256,
        }


@dataclass(frozen=True)
class SceneScriptDTO:
    topic_id: str
    scene_id: str
    scene_script: dict[str, Any] | None
    summary: ArtifactSummaryDTO

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "scene_id": self.scene_id,
            "scene_script": self.scene_script,
            "summary": self.summary.to_dict(),
        }


@dataclass(frozen=True)
class FinalScriptDTO:
    topic_id: str
    final_script: str | None
    summary: ArtifactSummaryDTO

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "final_script": self.final_script,
            "summary": self.summary.to_dict(),
        }


@dataclass(frozen=True)
class ValidationSummaryDTO:
    available: bool
    status: str | None = None
    artifact_kind: str | None = None
    artifact_id: str | None = None
    revision_id: str | None = None
    content_sha256: str | None = None
    validator_version: str | None = None
    created_at: str | None = None
    stale: bool = False
    stale_reason: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    valid: bool | None = None
    script_sha256: str | None = None
    char_count: int | None = None
    word_count: int | None = None
    line_count: int | None = None
    timestamp: str | None = None
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "status": self.status,
            "artifact_kind": self.artifact_kind,
            "artifact_id": self.artifact_id,
            "revision_id": self.revision_id,
            "content_sha256": self.content_sha256,
            "validator_version": self.validator_version,
            "created_at": self.created_at,
            "stale": self.stale,
            "stale_reason": self.stale_reason,
            "metrics": dict(self.metrics),
            "valid": self.valid,
            "script_sha256": self.script_sha256,
            "char_count": self.char_count,
            "word_count": self.word_count,
            "line_count": self.line_count,
            "timestamp": self.timestamp,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class FactCheckSummaryDTO:
    available: bool
    artifact_kind: str | None = None
    artifact_id: str | None = None
    revision_id: str | None = None
    content_sha256: str | None = None
    validator_version: str | None = None
    created_at: str | None = None
    stale: bool = False
    stale_reason: str | None = None
    metrics: dict[str, Any] = field(default_factory=dict)
    status: str | None = None
    script_sha256: str | None = None
    claims_checked: int | None = None
    supported: int | None = None
    insufficient: int | None = None
    uncertain: int | None = None
    contradicted: int | None = None
    not_checkable: int | None = None
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "artifact_kind": self.artifact_kind,
            "artifact_id": self.artifact_id,
            "revision_id": self.revision_id,
            "content_sha256": self.content_sha256,
            "validator_version": self.validator_version,
            "created_at": self.created_at,
            "stale": self.stale,
            "stale_reason": self.stale_reason,
            "metrics": dict(self.metrics),
            "status": self.status,
            "script_sha256": self.script_sha256,
            "claims_checked": self.claims_checked,
            "supported": self.supported,
            "insufficient": self.insufficient,
            "uncertain": self.uncertain,
            "contradicted": self.contradicted,
            "not_checkable": self.not_checkable,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "limitations": list(self.limitations),
        }


@dataclass(frozen=True)
class ContentQualitySummaryDTO:
    available: bool
    status: str | None = None
    artifact_kind: str | None = None
    artifact_id: str | None = None
    revision_id: str | None = None
    content_sha256: str | None = None
    validator_version: str | None = None
    created_at: str | None = None
    stale: bool = False
    stale_reason: str | None = None
    blockers: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    metrics: dict[str, Any] = field(default_factory=dict)
    recommendations: tuple[str, ...] = ()
    evidence: tuple[dict[str, Any], ...] = ()
    unresolved_claims: tuple[dict[str, Any], ...] = ()
    editorial_rubric: dict[str, Any] = field(default_factory=dict)
    source_anchors: tuple[dict[str, Any], ...] = ()
    editorial_review: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "status": self.status,
            "artifact_kind": self.artifact_kind,
            "artifact_id": self.artifact_id,
            "revision_id": self.revision_id,
            "content_sha256": self.content_sha256,
            "validator_version": self.validator_version,
            "created_at": self.created_at,
            "stale": self.stale,
            "stale_reason": self.stale_reason,
            "blockers": list(self.blockers),
            "warnings": list(self.warnings),
            "metrics": dict(self.metrics),
            "recommendations": list(self.recommendations),
            "evidence": [dict(item) for item in self.evidence],
            "unresolved_claims": [
                dict(item) for item in self.unresolved_claims
            ],
            "editorial_rubric": dict(self.editorial_rubric),
            "source_anchors": [dict(item) for item in self.source_anchors],
            "editorial_review": dict(self.editorial_review),
        }


@dataclass(frozen=True)
class TopicWorkspaceDTO:
    topic_id: str
    topic_metadata: dict[str, Any]
    topic_status: str
    context_summary: dict[str, Any]
    prompt_stages: tuple[dict[str, Any], ...]
    outline: OutlineDTO
    scenes: SceneListDTO
    scene_scripts: tuple[SceneScriptDTO, ...]
    final_script: FinalScriptDTO
    validation_summary: ValidationSummaryDTO
    fact_check_summary: FactCheckSummaryDTO
    content_quality_summary: ContentQualitySummaryDTO
    generation_status: dict[str, Any]
    artifact_summaries: tuple[ArtifactSummaryDTO, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "topic_metadata": dict(self.topic_metadata),
            "topic_status": self.topic_status,
            "context_summary": dict(self.context_summary),
            "prompt_stages": [
                dict(stage) for stage in self.prompt_stages
            ],
            "outline": self.outline.to_dict(),
            "scenes": self.scenes.to_dict(),
            "scene_scripts": [
                script.to_dict() for script in self.scene_scripts
            ],
            "final_script": self.final_script.to_dict(),
            "validation_summary": self.validation_summary.to_dict(),
            "fact_check_summary": self.fact_check_summary.to_dict(),
            "content_quality_summary": self.content_quality_summary.to_dict(),
            "generation_status": dict(self.generation_status),
            "artifact_summaries": [
                summary.to_dict() for summary in self.artifact_summaries
            ],
        }


@dataclass(frozen=True)
class DraftSaveRequest:
    content: Any
    expected_content_sha256: str
    base_revision_id: str | None = None
    base_content_sha256: str | None = None
    editor_state: dict[str, Any] = field(default_factory=dict)
    updated_by: str = "workspace"

    def __post_init__(self) -> None:
        _require_sha256(
            self.expected_content_sha256,
            "expected_content_sha256",
        )
        if self.base_revision_id is not None:
            _require_non_empty_string(
                self.base_revision_id,
                "base_revision_id",
            )
        if self.base_content_sha256 is not None:
            _require_sha256(
                self.base_content_sha256,
                "base_content_sha256",
            )
        if not isinstance(self.editor_state, dict):
            raise ValidationError("editor_state must be an object")
        _require_non_empty_string(self.updated_by, "updated_by")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DraftSaveRequest":
        _reject_unknown_fields(
            data,
            {
                "content",
                "expected_content_sha256",
                "base_revision_id",
                "base_content_sha256",
                "editor_state",
                "updated_by",
            },
            "draft save request",
        )
        if "content" not in data:
            raise ValidationError("content is required")
        return cls(
            content=data["content"],
            expected_content_sha256=_require_string_field(
                data,
                "expected_content_sha256",
            ),
            base_revision_id=_optional_string_field(
                data,
                "base_revision_id",
            ),
            base_content_sha256=_optional_string_field(
                data,
                "base_content_sha256",
            ),
            editor_state=_mapping_field(
                data,
                "editor_state",
                default={},
            ),
            updated_by=_string_field(
                data,
                "updated_by",
                default="workspace",
            ),
        )


@dataclass(frozen=True)
class DraftSaveResult:
    artifact: ArtifactSummaryDTO
    draft_id: str
    base_revision_id: str
    base_content_sha256: str
    current_content_sha256: str
    validation_state: str
    updated_at: str

    @classmethod
    def from_draft(
        cls,
        draft: ArtifactDraft,
        summary: ArtifactSummaryDTO,
    ) -> "DraftSaveResult":
        return cls(
            artifact=summary,
            draft_id=draft.draft_id,
            base_revision_id=draft.base_revision_id,
            base_content_sha256=draft.base_content_sha256,
            current_content_sha256=draft.current_content_sha256,
            validation_state=draft.validation_state.value,
            updated_at=draft.updated_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact": self.artifact.to_dict(),
            "draft_id": self.draft_id,
            "base_revision_id": self.base_revision_id,
            "base_content_sha256": self.base_content_sha256,
            "current_content_sha256": self.current_content_sha256,
            "validation_state": self.validation_state,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class ApprovalRequest:
    expected_current_content_sha256: str | None = None
    revision_id: str | None = None
    approved_by: str = "workspace"
    comment: str | None = None

    def __post_init__(self) -> None:
        if self.expected_current_content_sha256 is not None:
            _require_sha256(
                self.expected_current_content_sha256,
                "expected_current_content_sha256",
            )
        if self.revision_id is not None:
            _require_non_empty_string(self.revision_id, "revision_id")
        _require_non_empty_string(self.approved_by, "approved_by")
        if self.comment is not None and not isinstance(self.comment, str):
            raise ValidationError("comment must be a string or null")

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ApprovalRequest":
        _reject_unknown_fields(
            data,
            {
                "expected_current_content_sha256",
                "revision_id",
                "approved_by",
                "comment",
            },
            "approval request",
        )
        return cls(
            expected_current_content_sha256=_optional_string_field(
                data,
                "expected_current_content_sha256",
            ),
            revision_id=_optional_string_field(data, "revision_id"),
            approved_by=_string_field(
                data,
                "approved_by",
                default="workspace",
            ),
            comment=_optional_string_field(
                data,
                "comment",
                allow_empty=True,
            ),
        )


@dataclass(frozen=True)
class ApprovalResult:
    artifact: ArtifactSummaryDTO
    approved_revision_id: str
    approved_content_sha256: str
    approved_at: str

    @classmethod
    def from_approval(
        cls,
        approval: ApprovalPointer,
        summary: ArtifactSummaryDTO,
    ) -> "ApprovalResult":
        return cls(
            artifact=summary,
            approved_revision_id=approval.approved_revision_id,
            approved_content_sha256=approval.approved_content_sha256,
            approved_at=approval.approved_at,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact": self.artifact.to_dict(),
            "approved_revision_id": self.approved_revision_id,
            "approved_content_sha256": self.approved_content_sha256,
            "approved_at": self.approved_at,
        }


@dataclass(frozen=True)
class CompareResultDTO:
    artifact_ref: ArtifactRef
    left: RevisionSummaryDTO
    right: RevisionSummaryDTO
    changed: bool
    diff_format: str
    diff: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_ref": self.artifact_ref.to_dict(),
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "changed": self.changed,
            "diff_format": self.diff_format,
            "diff": self.diff,
        }


def _reject_unknown_fields(
    data: Mapping[str, Any],
    allowed: set[str],
    label: str,
) -> None:
    if not isinstance(data, Mapping):
        raise ValidationError(f"{label} must be an object")
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ValidationError(
            f"unknown {label} fields: {', '.join(unknown)}"
        )


def _require_string_field(
    data: Mapping[str, Any],
    field_name: str,
) -> str:
    if field_name not in data:
        raise ValidationError(f"{field_name} is required")
    value = data[field_name]
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _string_field(
    data: Mapping[str, Any],
    field_name: str,
    *,
    default: str,
) -> str:
    value = data.get(field_name, default)
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string")
    return value


def _optional_string_field(
    data: Mapping[str, Any],
    field_name: str,
    *,
    allow_empty: bool = False,
) -> str | None:
    value = data.get(field_name)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string or null")
    if not allow_empty and not value:
        raise ValidationError(
            f"{field_name} must be a non-empty string or null"
        )
    return value


def _mapping_field(
    data: Mapping[str, Any],
    field_name: str,
    *,
    default: dict[str, Any],
) -> dict[str, Any]:
    value = data.get(field_name, default)
    if not isinstance(value, dict):
        raise ValidationError(f"{field_name} must be an object")
    return dict(value)


def _require_non_empty_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")


def _require_sha256(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValidationError(f"{field_name} must be a lowercase SHA-256")
