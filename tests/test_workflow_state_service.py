"""Verify production progress and next actions for different project states."""

from __future__ import annotations

from copy import deepcopy

from core.application.workflow import derive_workflow_snapshot


def _summary(
    artifact_id: str,
    *,
    available: bool = False,
    approved: bool = False,
    draft: bool = False,
    stale: bool = False,
) -> dict:
    return {
        "artifact_kind": artifact_id,
        "artifact_id": artifact_id,
        "available": available,
        "revision_count": 1 if available else 0,
        "draft_exists": draft,
        "approved_revision_id": f"rev_{artifact_id}" if approved else None,
        "draft_stale": stale,
        "approval_stale": False,
    }


def _workspace(*, context: bool = True) -> dict:
    outline = _summary("outline")
    scene_plan = _summary("scene_plan")
    final = _summary("final_script")
    return {
        "context_summary": {"available": context},
        "prompt_stages": [{"stage": "outline"}],
        "outline": {"summary": outline},
        "scenes": {"scene_plan_summary": scene_plan},
        "scene_scripts": [],
        "final_script": {"summary": final},
        "validation_summary": {"available": False, "stale": False},
        "fact_check_summary": {"available": False, "stale": False},
        "content_quality_summary": {"available": False, "stale": False},
        "artifact_summaries": [outline, scene_plan, final],
    }


def _readiness(status: str = "NOT_READY") -> dict:
    keys = (
        "script.validation",
        "script.fact_check",
        "script.content_quality",
        "audio.attached",
        "audio.readable",
        "audio.duration",
        "visuals.coverage",
    )
    return {
        "status": status,
        "quality_gate_state": "blocked",
        "checks": [
            {"key": key, "status": "WARNING", "required": False}
            for key in keys
        ],
        "blockers": [],
    }


def _derive(
    workspace: dict,
    *,
    sources: list[dict] | None = None,
    jobs: list[dict] | None = None,
    render: dict | None = None,
    readiness: dict | None = None,
    exports: list[dict] | None = None,
) -> dict[str, dict]:
    snapshot = derive_workflow_snapshot(
        "demo",
        workspace=workspace,
        sources={"sources": sources or []},
        jobs=jobs or [],
        render=render or {"jobs": [], "readiness": {"blockers": []}},
        export_readiness=readiness or _readiness(),
        exports={"exports": exports or []},
    ).to_dict()
    return {stage["key"]: stage for stage in snapshot["stages"]}


def test_empty_workspace_never_invents_generated_or_approved_state() -> None:
    stages = _derive(_workspace())

    assert stages["project"]["state"] == "READY"
    assert stages["research"]["state"] == "NOT_STARTED"
    assert stages["write"]["state"] == "NOT_STARTED"
    assert stages["review"]["state"] == "BLOCKED"
    assert stages["produce"]["state"] == "BLOCKED"
    assert stages["render"]["state"] == "BLOCKED"
    assert stages["deliver"]["state"] == "BLOCKED"


def test_active_and_failed_jobs_drive_write_state() -> None:
    workspace = _workspace()
    running = {
        "job_id": "job_running",
        "operation": "regenerate_outline",
        "status": "RUNNING",
        "requested_at": "2026-08-01T10:00:00Z",
        "progress": 40,
    }
    failed = {
        "job_id": "job_failed",
        "operation": "regenerate_outline",
        "status": "FAILED",
        "requested_at": "2026-08-01T11:00:00Z",
        "error": {"message": "Provider response failed validation."},
    }

    assert _derive(workspace, jobs=[running])["write"]["state"] == "IN_PROGRESS"
    failed_stage = _derive(workspace, jobs=[running, failed])["write"]
    assert failed_stage["state"] == "FAILED"
    assert failed_stage["blockers"] == ["Provider response failed validation."]


def test_stale_artifact_overrides_prior_ready_approval() -> None:
    workspace = _workspace()
    final = _summary("final_script", available=True, approved=True, stale=True)
    workspace["final_script"] = {"summary": final}
    workspace["artifact_summaries"][-1] = final

    write = _derive(workspace)["write"]

    assert write["state"] == "STALE"
    assert write["evidence"]["stale_artifact_count"] == 1


def test_validated_video_marks_delivery_in_progress_before_export() -> None:
    stages = _derive(
        _workspace(),
        render={
            "jobs": [],
            "current_video_revision": {"video_revision_id": "video_1"},
            "validation": {"valid": True},
            "readiness": {"tools_ready": True, "blockers": []},
        },
    )

    assert stages["render"]["state"] == "READY"
    assert stages["deliver"]["state"] == "IN_PROGRESS"
    assert stages["deliver"]["evidence"]["validated_video"] is True


def test_complete_persisted_evidence_makes_all_stages_ready() -> None:
    workspace = _workspace()
    outline = _summary("outline", available=True, approved=True)
    scene_plan = _summary("scene_plan", available=True, approved=True)
    final = _summary("final_script", available=True, approved=True)
    workspace.update(
        {
            "outline": {"summary": outline},
            "scenes": {"scene_plan_summary": scene_plan},
            "final_script": {"summary": final},
            "artifact_summaries": [outline, scene_plan, final],
            "validation_summary": {"available": True, "stale": False},
            "fact_check_summary": {"available": True, "stale": False},
            "content_quality_summary": {"available": True, "stale": False},
        }
    )
    readiness = _readiness("READY")
    for check in readiness["checks"]:
        check["status"] = "READY"
    render = {
        "jobs": [{"job_id": "render_1", "status": "succeeded", "created_at": "2026-08-01T12:00:00Z"}],
        "current_video_revision": {"video_revision_id": "video_1"},
        "validation": {"valid": True},
        "readiness": {"tools_ready": True, "blockers": []},
    }

    stages = _derive(
        workspace,
        sources=[{"source_id": "source_1", "enabled": True}],
        render=render,
        readiness=readiness,
        exports=[{"export_id": "export_1"}],
    )

    assert {stage["state"] for stage in stages.values()} == {"READY"}
    assert stages["deliver"]["evidence"]["export_count"] == 1


def test_workflow_stage_mapping_is_versioned_and_stable() -> None:
    workspace = _workspace()
    snapshot = derive_workflow_snapshot(
        "demo",
        workspace=deepcopy(workspace),
        sources={"sources": []},
        jobs=[],
        render={"jobs": [], "readiness": {"blockers": []}},
        export_readiness=_readiness(),
        exports={"exports": []},
    ).to_dict()

    assert snapshot["schema_version"] == 1
    assert [stage["key"] for stage in snapshot["stages"]] == [
        "project",
        "research",
        "write",
        "review",
        "produce",
        "render",
        "deliver",
    ]
    assert snapshot["stages"][2]["views"] == [
        "outline",
        "scenes",
        "scripts",
        "final",
    ]
