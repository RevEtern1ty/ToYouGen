"""Derive workflow progress and the next available actions from project state."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable, Mapping, Sequence


WORKFLOW_SCHEMA_VERSION = 1


class WorkflowState(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    BLOCKED = "BLOCKED"
    READY = "READY"
    STALE = "STALE"
    FAILED = "FAILED"


@dataclass(frozen=True)
class WorkflowStage:
    key: str
    label: str
    state: WorkflowState
    primary_view: str
    views: tuple[str, ...]
    next_action: str
    blockers: tuple[str, ...] = ()
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "state": self.state.value,
            "primary_view": self.primary_view,
            "views": list(self.views),
            "next_action": self.next_action,
            "blockers": list(self.blockers),
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class WorkflowSnapshot:
    topic_id: str
    stages: tuple[WorkflowStage, ...]
    schema_version: int = WORKFLOW_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "topic_id": self.topic_id,
            "stages": [stage.to_dict() for stage in self.stages],
        }


def derive_workflow_snapshot(
    topic_id: str,
    *,
    workspace: Mapping[str, Any],
    sources: Mapping[str, Any],
    jobs: Sequence[Mapping[str, Any]],
    render: Mapping[str, Any],
    export_readiness: Mapping[str, Any],
    exports: Mapping[str, Any],
) -> WorkflowSnapshot:
    """Derive the seven operator stages from persisted backend evidence."""

    summaries = _artifact_summaries(workspace)
    checks = _checks_by_key(export_readiness)
    context_ready = bool(
        _mapping(workspace.get("context_summary")).get("available")
    )
    source_items = _mapping_list(sources.get("sources"))
    enabled_sources = [item for item in source_items if item.get("enabled") is not False]
    final_summary = _mapping(
        _mapping(workspace.get("final_script")).get("summary")
    )
    final_approved = bool(final_summary.get("approved_revision_id"))
    stale_artifacts = [summary for summary in summaries if _is_stale(summary)]
    write_progress = any(_has_progress(summary) for summary in summaries)

    project = WorkflowStage(
        key="project",
        label="Project",
        state=(WorkflowState.READY if context_ready else WorkflowState.NOT_STARTED),
        primary_view="overview",
        views=("overview", "context", "prompts", "settings"),
        next_action=(
            "Review project settings and context."
            if context_ready
            else "Add project context before generation."
        ),
        blockers=(() if context_ready else ("Project context is missing.",)),
        evidence={
            "context_available": context_ready,
            "prompt_stage_count": len(_mapping_list(workspace.get("prompt_stages"))),
        },
    )

    research_state = WorkflowState.READY if enabled_sources else WorkflowState.NOT_STARTED
    research_blockers: tuple[str, ...] = ()
    if not context_ready:
        research_state = WorkflowState.BLOCKED
        research_blockers = ("Complete the Project stage first.",)
    research = WorkflowStage(
        key="research",
        label="Research",
        state=research_state,
        primary_view="sources",
        views=("sources",),
        next_action=(
            "Review enabled source evidence."
            if enabled_sources
            else "Add and review source evidence."
        ),
        blockers=research_blockers,
        evidence={
            "source_count": len(source_items),
            "enabled_source_count": len(enabled_sources),
        },
    )

    write_job = _latest_job(jobs, _WRITE_OPERATIONS)
    write_state = _job_override(write_job)
    if write_state is None:
        if stale_artifacts:
            write_state = WorkflowState.STALE
        elif final_approved:
            write_state = WorkflowState.READY
        elif write_progress:
            write_state = WorkflowState.IN_PROGRESS
        elif not context_ready:
            write_state = WorkflowState.BLOCKED
        else:
            write_state = WorkflowState.NOT_STARTED
    write = WorkflowStage(
        key="write",
        label="Write",
        state=write_state,
        primary_view="outline",
        views=("outline", "scenes", "scripts", "final"),
        next_action=_write_next_action(write_state, workspace),
        blockers=_write_blockers(write_state, context_ready, stale_artifacts, write_job),
        evidence={
            "artifact_count": len(summaries),
            "artifacts_with_progress": sum(_has_progress(item) for item in summaries),
            "stale_artifact_count": len(stale_artifacts),
            "final_script_approved": final_approved,
            "latest_job": _job_evidence(write_job),
        },
    )

    review_keys = (
        "script.validation",
        "script.fact_check",
        "script.content_quality",
    )
    review_checks = [checks[key] for key in review_keys if key in checks]
    quality_summaries = [
        _mapping(workspace.get("validation_summary")),
        _mapping(workspace.get("fact_check_summary")),
        _mapping(workspace.get("content_quality_summary")),
    ]
    quality_stale = any(item.get("stale") is True for item in quality_summaries)
    review_job = _latest_job(jobs, _REVIEW_OPERATIONS)
    review_state = _job_override(review_job)
    if review_state is None:
        if quality_stale:
            review_state = WorkflowState.STALE
        elif review_checks and all(item.get("status") == "READY" for item in review_checks):
            review_state = WorkflowState.READY
        elif not final_approved:
            review_state = WorkflowState.BLOCKED
        elif any(item.get("available") for item in quality_summaries):
            review_state = WorkflowState.BLOCKED
        else:
            review_state = WorkflowState.NOT_STARTED
    review_blockers = _blocker_messages(export_readiness, {"quality"})
    if not final_approved:
        review_blockers = ("Approve a fresh final script first.",)
    review = WorkflowStage(
        key="review",
        label="Review",
        state=review_state,
        primary_view="quality",
        views=("quality", "history"),
        next_action=(
            "Review current quality evidence."
            if review_state is WorkflowState.READY
            else "Run validation, fact-check, and content-quality analysis."
        ),
        blockers=_failure_blocker(review_job) or review_blockers,
        evidence={
            "checks": {key: checks.get(key, {}).get("status", "MISSING") for key in review_keys},
            "stale": quality_stale,
            "latest_job": _job_evidence(review_job),
        },
    )

    produce_keys = (
        "audio.attached",
        "audio.readable",
        "audio.duration",
        "visuals.coverage",
    )
    produce_checks = [checks[key] for key in produce_keys if key in checks]
    produce_ready = (
        len(produce_checks) == len(produce_keys)
        and all(item.get("status") == "READY" for item in produce_checks)
    )
    produce_progress = any(item.get("status") == "READY" for item in produce_checks)
    if produce_ready:
        produce_state = WorkflowState.READY
    elif review_state is not WorkflowState.READY:
        produce_state = WorkflowState.BLOCKED
    elif produce_progress:
        produce_state = WorkflowState.IN_PROGRESS
    else:
        produce_state = WorkflowState.NOT_STARTED
    produce = WorkflowStage(
        key="produce",
        label="Produce",
        state=produce_state,
        primary_view="audio",
        views=("audio", "visuals"),
        next_action=(
            "Review approved audio and visual coverage."
            if produce_ready
            else "Complete approved audio and visual coverage."
        ),
        blockers=(
            ("Complete the Review stage first.",)
            if review_state is not WorkflowState.READY
            else _blocker_messages(export_readiness, {"audio", "visuals"})
        ),
        evidence={
            "checks": {key: checks.get(key, {}).get("status", "MISSING") for key in produce_keys},
        },
    )

    render_jobs = _mapping_list(render.get("jobs"))
    render_job = _latest_job(render_jobs, None, timestamp_fields=("created_at", "updated_at"))
    render_state = _render_job_override(render_job)
    validation = _mapping(render.get("validation"))
    validated_video = bool(render.get("current_video_revision")) and validation.get("valid") is True
    if render_state is None:
        if validated_video:
            render_state = WorkflowState.READY
        elif produce_state is not WorkflowState.READY:
            render_state = WorkflowState.BLOCKED
        elif render.get("video_revisions"):
            render_state = WorkflowState.IN_PROGRESS
        else:
            render_state = WorkflowState.NOT_STARTED
    render_stage = WorkflowStage(
        key="render",
        label="Render",
        state=render_state,
        primary_view="render",
        views=("render", "jobs"),
        next_action=(
            "Review the validated render."
            if validated_video
            else "Preview the plan and start a render."
        ),
        blockers=(
            _failure_blocker(render_job)
            or (
                ("Complete the Produce stage first.",)
                if produce_state is not WorkflowState.READY
                else tuple(_strings(_mapping(render.get("readiness")).get("blockers")))
            )
        ),
        evidence={
            "validated_video": validated_video,
            "tools_ready": _mapping(render.get("readiness")).get("tools_ready") is True,
            "latest_job": _job_evidence(render_job),
        },
    )

    export_items = _mapping_list(exports.get("exports"))
    readiness_status = str(export_readiness.get("status") or "NOT_READY")
    if export_items or readiness_status in {"READY", "READY_WITH_WARNINGS"}:
        deliver_state = WorkflowState.READY
    elif render_state is not WorkflowState.READY:
        deliver_state = WorkflowState.BLOCKED
    elif validated_video:
        deliver_state = WorkflowState.IN_PROGRESS
    else:
        deliver_state = WorkflowState.NOT_STARTED
    deliver = WorkflowStage(
        key="deliver",
        label="Deliver",
        state=deliver_state,
        primary_view="export",
        views=("export",),
        next_action=(
            "Inspect or create the immutable delivery package."
            if deliver_state is WorkflowState.READY
            else "Resolve export-readiness blockers."
        ),
        blockers=(
            ("Complete a validated render first.",)
            if render_state is not WorkflowState.READY
            else _blocker_messages(export_readiness, None)
        ),
        evidence={
            "export_count": len(export_items),
            "validated_video": validated_video,
            "readiness_status": readiness_status,
            "quality_gate_state": export_readiness.get("quality_gate_state"),
        },
    )

    return WorkflowSnapshot(
        topic_id=topic_id,
        stages=(project, research, write, review, produce, render_stage, deliver),
    )


_WRITE_OPERATIONS = frozenset(
    {
        "regenerate_outline",
        "generate_scene_plan",
        "regenerate_scene",
        "regenerate_scene_script",
        "assemble_final_script",
    }
)
_REVIEW_OPERATIONS = frozenset(
    {"validate_artifact", "fact_check_artifact", "analyze_content_quality"}
)
_ACTIVE_JOB_STATES = frozenset(
    {"QUEUED", "RUNNING", "CANCEL_REQUESTED", "queued", "running", "cancelling"}
)


def _artifact_summaries(workspace: Mapping[str, Any]) -> list[dict[str, Any]]:
    return _mapping_list(workspace.get("artifact_summaries"))


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _mapping_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    return [dict(item) for item in value if isinstance(item, Mapping)]


def _strings(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in value if isinstance(item, str) and item]


def _has_progress(summary: Mapping[str, Any]) -> bool:
    return bool(
        summary.get("available")
        or summary.get("draft_exists")
        or summary.get("approved_revision_id")
        or int(summary.get("revision_count") or 0) > 0
    )


def _is_stale(summary: Mapping[str, Any]) -> bool:
    return summary.get("draft_stale") is True or summary.get("approval_stale") is True


def _checks_by_key(readiness: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item["key"]): item
        for item in _mapping_list(readiness.get("checks"))
        if isinstance(item.get("key"), str)
    }


def _latest_job(
    jobs: Sequence[Mapping[str, Any]],
    operations: Iterable[str] | None,
    *,
    timestamp_fields: tuple[str, ...] = ("requested_at", "created_at", "updated_at"),
) -> dict[str, Any] | None:
    allowed = set(operations) if operations is not None else None
    candidates = [
        dict(job)
        for job in jobs
        if allowed is None or job.get("operation") in allowed
    ]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda job: tuple(str(job.get(field) or "") for field in timestamp_fields),
    )


def _job_override(job: Mapping[str, Any] | None) -> WorkflowState | None:
    if not job:
        return None
    status = str(job.get("status") or "")
    if status in _ACTIVE_JOB_STATES:
        return WorkflowState.IN_PROGRESS
    if status == "FAILED":
        return WorkflowState.FAILED
    return None


def _render_job_override(job: Mapping[str, Any] | None) -> WorkflowState | None:
    if not job:
        return None
    status = str(job.get("status") or "")
    if status in _ACTIVE_JOB_STATES:
        return WorkflowState.IN_PROGRESS
    if status in {"FAILED", "failed"}:
        return WorkflowState.FAILED
    return None


def _job_evidence(job: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not job:
        return None
    return {
        key: job.get(key)
        for key in ("job_id", "operation", "status", "current_stage", "progress")
        if key in job
    }


def _failure_blocker(job: Mapping[str, Any] | None) -> tuple[str, ...]:
    if not job or str(job.get("status") or "").casefold() != "failed":
        return ()
    error = _mapping(job.get("error"))
    message = error.get("message") or job.get("error_message") or "The latest job failed."
    return (str(message),)


def _blocker_messages(
    readiness: Mapping[str, Any],
    stages: set[str] | None,
) -> tuple[str, ...]:
    messages: list[str] = []
    for blocker in _mapping_list(readiness.get("blockers")):
        stage = str(blocker.get("stage") or "").casefold()
        if stages is not None and stage not in stages:
            continue
        message = blocker.get("message")
        if isinstance(message, str) and message and message not in messages:
            messages.append(message)
    return tuple(messages)


def _write_next_action(
    state: WorkflowState,
    workspace: Mapping[str, Any],
) -> str:
    if state is WorkflowState.READY:
        return "Review the fresh approved final script."
    if state is WorkflowState.STALE:
        return "Regenerate or reapprove stale downstream writing artifacts."
    if state is WorkflowState.FAILED:
        return "Inspect the latest writing job and retry after correction."
    outline = _mapping(_mapping(workspace.get("outline")).get("summary"))
    if not _has_progress(outline):
        return "Generate or draft the outline."
    scene_plan = _mapping(_mapping(workspace.get("scenes")).get("scene_plan_summary"))
    if not scene_plan.get("approved_revision_id"):
        return "Complete and approve the scene plan."
    return "Complete scene scripts and approve the final script."


def _write_blockers(
    state: WorkflowState,
    context_ready: bool,
    stale: Sequence[Mapping[str, Any]],
    job: Mapping[str, Any] | None,
) -> tuple[str, ...]:
    failed = _failure_blocker(job)
    if failed:
        return failed
    if not context_ready:
        return ("Complete the Project stage first.",)
    if state is WorkflowState.STALE:
        identifiers = [
            str(item.get("artifact_id") or item.get("artifact_kind") or "artifact")
            for item in stale
        ]
        return ("Stale writing artifacts: " + ", ".join(identifiers),)
    return ()
