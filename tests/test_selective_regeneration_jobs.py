from __future__ import annotations

import json
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from cli.parser import build_parser
from core.application.artifacts.migration_service import (
    ArtifactMigrationService,
)
from core.application.generation import SelectiveRegenerationService
from core.application.jobs import (
    GenerationJobApplication,
    GenerationJobRunner,
    GenerationJobService,
)
from core.application.quality import QualityActionService
from core.application.workspace.artifact_editor import ArtifactEditorService
from core.application.workspace.topic_workspace_service import (
    TopicWorkspaceService,
)
from core.domain.artifacts.revision import (
    ArtifactKind,
    ArtifactRef,
    ArtifactSource,
    ArtifactStatus,
)
from core.domain.artifacts.stale import StaleReason
from core.domain.generation_job import GenerationJobStatus
from core.domain.prompts import PromptStage
from core.infrastructure.storage.prompt_store import PromptTemplateStore
from core.infrastructure.storage.topic_registry import TopicEntry
from exceptions.generation import GenerationError
from exceptions.validation import ValidationError
from ui.backend.routes import UIHandler
from ui.backend.workspace_api import WorkspaceApi


TOPIC_ID = "selective_demo"
OUTLINE = ArtifactRef(ArtifactKind.OUTLINE)
SCENE_A = ArtifactRef(ArtifactKind.SCENE, "scene_001")
SCENE_B = ArtifactRef(ArtifactKind.SCENE, "scene_002")
SCRIPT_A = ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_001")
SCRIPT_B = ArtifactRef(ArtifactKind.SCENE_SCRIPT, "scene_002")
FINAL_SCRIPT = ArtifactRef(ArtifactKind.FINAL_SCRIPT)


@pytest.fixture
def selective_runtime(tmp_path: Path) -> dict:
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "output"
    topic_input = data_dir / TOPIC_ID
    topic_output = output_dir / TOPIC_ID
    selected = topic_output / "text_generation"
    topic_input.mkdir(parents=True)
    selected.mkdir(parents=True)

    (topic_input / "topic.yaml").write_text(
        (
            f"id: {TOPIC_ID}\n"
            "title: Selective Demo\n"
            "status: approved\n"
        ),
        encoding="utf-8",
    )
    (topic_input / "context.txt").write_text(
        (
            "The verified local context explains a documented educational "
            "topic with two connected sections."
        ),
        encoding="utf-8",
    )
    (topic_input / "config.yaml").write_text("{}\n", encoding="utf-8")
    facts = (
        "- id: fact_001\n"
        "  text: The topic has a verified local source.\n"
    )
    (topic_input / "facts.yaml").write_text(facts, encoding="utf-8")
    (topic_output / "facts.yaml").write_text(facts, encoding="utf-8")

    outline = _outline()
    scenes = _scenes()
    scripts = _scene_scripts()
    _write_json(topic_output / "outline.json", outline)
    _write_json(selected / "outline_selected.json", outline)
    _write_json(topic_output / "scenes.json", scenes)
    _write_json(selected / "scenes_selected.json", scenes)
    _write_json(topic_output / "scene_scripts.json", scripts)
    _write_json(selected / "scene_scripts_selected.json", scripts)
    (topic_output / "script.txt").write_text(
        _final_script(),
        encoding="utf-8",
    )

    ArtifactMigrationService(output_dir).migrate_topic(TOPIC_ID)
    editor = ArtifactEditorService(output_dir)
    regeneration = SelectiveRegenerationService(
        data_dir=data_dir,
        output_dir=output_dir,
        editor=editor,
    )
    quality = QualityActionService(
        data_dir=data_dir,
        output_dir=output_dir,
        revision_store=editor.revision_store,
    )
    return {
        "data_dir": data_dir,
        "output_dir": output_dir,
        "editor": editor,
        "regeneration": regeneration,
        "quality": quality,
    }


def test_regenerate_outline_creates_revision_and_preserves_state(
    selective_runtime: dict,
) -> None:
    editor = selective_runtime["editor"]
    regeneration = selective_runtime["regeneration"]
    approval = editor.approval_store.load_approval(TOPIC_ID, OUTLINE)
    draft = editor.draft_service.create_draft_from_revision(
        TOPIC_ID,
        OUTLINE,
        approval.approved_revision_id,
    )
    edited_content = dict(draft.content)
    edited_content["title"] = "Uncommitted outline draft"
    draft = editor.draft_service.save_draft(
        TOPIC_ID,
        OUTLINE,
        edited_content,
        expected_current_content_sha256=draft.current_content_sha256,
    )
    selected_path = (
        selective_runtime["output_dir"]
        / TOPIC_ID
        / "text_generation"
        / "outline_selected.json"
    )
    selected_before = selected_path.read_bytes()
    revisions_before = _revision_ids(editor, OUTLINE)
    default_prompt = PromptTemplateStore(
        data_dir=selective_runtime["data_dir"],
        output_dir=selective_runtime["output_dir"],
    ).load_default_template(PromptStage.OUTLINE)

    result = regeneration.regenerate_outline(
        TOPIC_ID,
        default_prompt.prompt_revision_id,
        mock=True,
        generation_run_id="job_outline_test",
    )

    assert len(result.revisions) == 1
    assert result.revision_ids[0] not in revisions_before
    assert result.revisions[0].source == ArtifactSource.GENERATED
    assert result.revisions[0].status == ArtifactStatus.GENERATED
    assert result.prompt_revision_id == default_prompt.prompt_revision_id
    assert result.provider == "mock"
    assert result.draft_preserved is True
    assert result.approval_unchanged is True
    assert (
        editor.draft_store.load_current_draft(
            TOPIC_ID,
            OUTLINE,
        ).current_content_sha256
        == draft.current_content_sha256
    )
    assert _approved_revision_id(editor, OUTLINE) == (
        approval.approved_revision_id
    )
    assert selected_path.read_bytes() == selected_before
    assert {
        impact.artifact_ref
        for impact in result.downstream_impacts
    } == {
        ArtifactRef(ArtifactKind.SCENE_PLAN),
        SCENE_A,
        SCENE_B,
        SCRIPT_A,
        SCRIPT_B,
        FINAL_SCRIPT,
    }
    assert all(
        impact.reason_if_activated
        == StaleReason.UPSTREAM_REVISION_CHANGED
        for impact in result.downstream_impacts
    )


def test_critical_selective_regeneration_and_quality_e2e(
    selective_runtime: dict,
) -> None:
    editor = selective_runtime["editor"]
    regeneration = selective_runtime["regeneration"]
    quality = selective_runtime["quality"]

    scene_a_approval = editor.approval_store.load_approval(
        TOPIC_ID,
        SCENE_A,
    )
    scene_a_draft = editor.draft_service.create_draft_from_revision(
        TOPIC_ID,
        SCENE_A,
        scene_a_approval.approved_revision_id,
    )
    scene_a_content = dict(scene_a_draft.content)
    scene_a_content["visual_summary"] = (
        "A manual scene A direction that must survive."
    )
    scene_a_draft = editor.draft_service.save_draft(
        TOPIC_ID,
        SCENE_A,
        scene_a_content,
        expected_current_content_sha256=(
            scene_a_draft.current_content_sha256
        ),
    )
    scene_a_revisions_before = _revision_ids(editor, SCENE_A)
    script_a_revisions_before = _revision_ids(editor, SCRIPT_A)
    script_b_revisions_before = _revision_ids(editor, SCRIPT_B)
    scene_b_approval_before = _approved_revision_id(editor, SCENE_B)

    scene_result = regeneration.regenerate_scene(
        TOPIC_ID,
        "scene_002",
        mock=True,
        generation_run_id="job_scene_b_test",
    )

    assert scene_result.target == SCENE_B
    assert scene_result.approval_unchanged is True
    assert _approved_revision_id(editor, SCENE_B) == (
        scene_b_approval_before
    )
    assert _revision_ids(editor, SCENE_A) == scene_a_revisions_before
    assert _revision_ids(editor, SCRIPT_A) == script_a_revisions_before
    assert _revision_ids(editor, SCRIPT_B) == script_b_revisions_before
    assert (
        editor.draft_store.load_current_draft(
            TOPIC_ID,
            SCENE_A,
        ).current_content_sha256
        == scene_a_draft.current_content_sha256
    )
    assert {
        impact.artifact_ref
        for impact in scene_result.downstream_impacts
    } == {SCRIPT_B, FINAL_SCRIPT}

    editor.approval_service.approve_revision(
        TOPIC_ID,
        SCENE_B,
        scene_result.revision_ids[0],
    )
    stale_script_b = regeneration.dependencies.current_stale_state(
        TOPIC_ID,
        SCRIPT_B,
    )
    assert stale_script_b.stale is True
    assert stale_script_b.reason == StaleReason.UPSTREAM_REVISION_CHANGED
    assert stale_script_b.source_artifact == SCENE_B
    assert stale_script_b.source_revision_id == scene_result.revision_ids[0]
    assert (
        regeneration.dependencies.current_stale_state(
            TOPIC_ID,
            SCRIPT_A,
        ).stale
        is False
    )

    script_result = regeneration.regenerate_scene_script(
        TOPIC_ID,
        "scene_002",
        mock=True,
        generation_run_id="job_script_b_test",
    )
    assert script_result.target == SCRIPT_B
    assert _revision_ids(editor, SCRIPT_A) == script_a_revisions_before
    assert len(_revision_ids(editor, SCRIPT_B)) == (
        len(script_b_revisions_before) + 1
    )
    assert _approved_revision_id(editor, SCRIPT_B) == (
        script_b_revisions_before[-1]
    )
    editor.approval_service.approve_revision(
        TOPIC_ID,
        SCRIPT_B,
        script_result.revision_ids[0],
    )

    first_assembly = regeneration.assemble_final_script(
        TOPIC_ID,
        generation_run_id="job_assembly_one",
    )
    final_draft = editor.draft_service.create_draft_from_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        first_assembly.revision_ids[0],
    )
    edited_final = (
        str(final_draft.content)
        + "\nManual final draft note that must survive reassembly.\n"
    )
    final_draft = editor.draft_service.save_draft(
        TOPIC_ID,
        FINAL_SCRIPT,
        edited_final,
        expected_current_content_sha256=(
            final_draft.current_content_sha256
        ),
    )

    second_assembly = regeneration.assemble_final_script(
        TOPIC_ID,
        generation_run_id="job_assembly_two",
    )
    assert second_assembly.revision_ids[0] != (
        first_assembly.revision_ids[0]
    )
    assert (
        editor.draft_store.load_current_draft(
            TOPIC_ID,
            FINAL_SCRIPT,
        ).current_content_sha256
        == final_draft.current_content_sha256
    )
    editor.approval_service.approve_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        second_assembly.revision_ids[0],
    )
    approved_final = editor.revision_store.load_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        second_assembly.revision_ids[0],
    )

    validation = quality.validate_artifact(
        TOPIC_ID,
        FINAL_SCRIPT,
        approved_final.revision_id,
    )
    fact_check = quality.fact_check_artifact(
        TOPIC_ID,
        FINAL_SCRIPT,
        approved_final.revision_id,
    )
    assert validation.revision_id == approved_final.revision_id
    assert validation.content_sha256 == approved_final.content_sha256
    assert validation.validator_version
    assert fact_check.revision_id == approved_final.revision_id
    assert fact_check.content_sha256 == approved_final.content_sha256
    assert fact_check.validator_version
    assert (
        quality.validation_status(
            TOPIC_ID,
            FINAL_SCRIPT,
            revision_id=approved_final.revision_id,
            content_sha256=approved_final.content_sha256,
        )["stale"]
        is False
    )

    changed_final = editor.revision_service.create_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        approved_final.content + "\nApproved content changed.\n",
        source=ArtifactSource.MANUAL_EDIT,
        parent_revision_id=approved_final.revision_id,
        status=ArtifactStatus.APPROVED,
    )
    editor.approval_service.approve_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        changed_final.revision_id,
    )
    validation_status = quality.validation_status(
        TOPIC_ID,
        FINAL_SCRIPT,
        revision_id=changed_final.revision_id,
        content_sha256=changed_final.content_sha256,
    )
    fact_status = quality.fact_check_status(
        TOPIC_ID,
        FINAL_SCRIPT,
        revision_id=changed_final.revision_id,
        content_sha256=changed_final.content_sha256,
    )
    assert validation_status["stale"] is True
    assert validation_status["stale_reason"] == (
        StaleReason.VALIDATION_OUTDATED.value
    )
    assert fact_status["stale"] is True
    assert fact_status["stale_reason"] == (
        StaleReason.VALIDATION_OUTDATED.value
    )


def test_quality_status_uses_report_for_exact_current_revision(
    selective_runtime: dict,
) -> None:
    editor = selective_runtime["editor"]
    quality = selective_runtime["quality"]
    original = editor.approval_service.get_approved_artifact(
        TOPIC_ID,
        FINAL_SCRIPT,
    )
    first = quality.validate_artifact(
        TOPIC_ID,
        FINAL_SCRIPT,
        original.revision_id,
    )
    newer = editor.revision_service.create_revision(
        TOPIC_ID,
        FINAL_SCRIPT,
        original.content + "\nAlternate revision.\n",
        source=ArtifactSource.MANUAL_EDIT,
        parent_revision_id=original.revision_id,
    )
    quality.validate_artifact(
        TOPIC_ID,
        FINAL_SCRIPT,
        newer.revision_id,
    )

    status = quality.validation_status(
        TOPIC_ID,
        FINAL_SCRIPT,
        revision_id=original.revision_id,
        content_sha256=original.content_sha256,
    )

    assert status["stale"] is False
    assert status["report"]["report_id"] == first.report_id


def test_job_lifecycle_retry_cancellation_reload_and_recovery(
    tmp_path: Path,
) -> None:
    output_dir = tmp_path / "output"
    service = GenerationJobService(output_dir)
    runner = GenerationJobRunner(service)

    queued = service.create_job(TOPIC_ID, "queued", OUTLINE)
    cancelled = service.request_cancellation(queued.job_id)
    assert cancelled.status == GenerationJobStatus.CANCELLED
    assert runner.execute(
        queued.job_id,
        lambda control: SimpleNamespace(revision_ids=()),
    ).status == GenerationJobStatus.CANCELLED

    attempts = 0

    def provider_failure(control):
        nonlocal attempts
        attempts += 1
        control.checkpoint("provider_call", 20)
        raise GenerationError("provider unavailable")

    failed_job = service.create_job(TOPIC_ID, "provider_failure", OUTLINE)
    failed = runner.execute(
        failed_job.job_id,
        provider_failure,
        max_attempts=2,
    )
    assert attempts == 2
    assert failed.status == GenerationJobStatus.FAILED
    assert failed.retry_count == 1
    assert failed.error is not None
    assert failed.error.retryable is True
    with pytest.raises(ValidationError, match="while running"):
        service.record_revision(failed.job_id, "rev_too_late")

    cancel_on_failure = service.create_job(
        TOPIC_ID,
        "cancel_on_failure",
        OUTLINE,
    )

    def fail_after_cancel(control):
        service.request_cancellation(cancel_on_failure.job_id)
        raise GenerationError("provider returned after cancellation")

    cancelled_failure = runner.execute(
        cancel_on_failure.job_id,
        fail_after_cancel,
    )
    assert cancelled_failure.status == GenerationJobStatus.CANCELLED
    assert cancelled_failure.current_stage == (
        "Cancelled at failure boundary"
    )

    boundary_job = service.create_job(
        TOPIC_ID,
        "cancel_between_stages",
        OUTLINE,
    )

    def cancel_between_stages(control):
        control.checkpoint("stage_one", 20)
        control.record_revision("rev_partial_cancelled")
        service.request_cancellation(boundary_job.job_id)
        control.checkpoint("stage_two", 60)
        return SimpleNamespace(revision_ids=())

    boundary_result = runner.execute(
        boundary_job.job_id,
        cancel_between_stages,
    )
    assert boundary_result.status == GenerationJobStatus.CANCELLED
    assert boundary_result.progress == 20
    assert boundary_result.result_revision_ids == (
        "rev_partial_cancelled",
    )

    succeeded_job = service.create_job(TOPIC_ID, "persisted", OUTLINE)
    succeeded = runner.execute(
        succeeded_job.job_id,
        lambda control: SimpleNamespace(
            revision_ids=("rev_persisted",)
        ),
    )
    reloaded = GenerationJobService(
        output_dir,
        recover_interrupted=False,
    )
    assert reloaded.get_job(succeeded.job_id) == succeeded
    assert succeeded.result_revision_ids == ("rev_persisted",)

    interrupted_job = reloaded.create_job(
        TOPIC_ID,
        "interrupted",
        OUTLINE,
    )
    reloaded.start(interrupted_job.job_id)
    reloaded.record_revision(
        interrupted_job.job_id,
        "rev_partial",
    )
    recovered_service = GenerationJobService(output_dir)
    recovered = recovered_service.get_job(interrupted_job.job_id)
    assert recovered.status == GenerationJobStatus.FAILED
    assert recovered.current_stage == "interrupted"
    assert recovered.error is not None
    assert recovered.error.retryable is True
    assert recovered.result_revision_ids == ("rev_partial",)
    assert (
        output_dir / recovered.log_reference
    ).is_file()


def test_corrupt_job_record_fails_closed_without_rewrite(tmp_path: Path) -> None:
    output_dir = tmp_path / "output"
    job_path = output_dir / ".jobs" / "job_corrupt.json"
    job_path.parent.mkdir(parents=True)
    corrupt_content = '{"status": "RUNNING"'
    job_path.write_text(corrupt_content, encoding="utf-8")

    with pytest.raises(ValidationError, match="Invalid JSON artifact"):
        GenerationJobService(output_dir)

    assert job_path.read_text(encoding="utf-8") == corrupt_content


def test_generation_job_application_executes_persisted_queued_job(
    selective_runtime: dict,
) -> None:
    application = GenerationJobApplication(
        data_dir=selective_runtime["data_dir"],
        output_dir=selective_runtime["output_dir"],
    )
    queued = application.submit_regenerate_outline(
        TOPIC_ID,
        mock=True,
        auto_start=False,
    )

    completed = GenerationJobApplication(
        data_dir=selective_runtime["data_dir"],
        output_dir=selective_runtime["output_dir"],
    ).execute_queued_job(queued.job_id)

    assert completed.status == GenerationJobStatus.SUCCEEDED
    assert len(completed.result_revision_ids) == 1


def test_regeneration_and_jobs_http_api_polling_and_errors(
    selective_runtime: dict,
) -> None:
    topic = TopicEntry(
        title="Selective Demo",
        status="approved",
    )
    workspace = TopicWorkspaceService(
        data_dir=selective_runtime["data_dir"],
        output_dir=selective_runtime["output_dir"],
        topic_loader=lambda topic_id: (
            topic
            if topic_id == TOPIC_ID
            else _raise_unknown_topic(topic_id)
        ),
        editor=selective_runtime["editor"],
    )
    router = WorkspaceApi(
        workspace,
        job_application=GenerationJobApplication(
            data_dir=selective_runtime["data_dir"],
            output_dir=selective_runtime["output_dir"],
        ),
    )

    class TestHandler(UIHandler):
        workspace_api_factory = staticmethod(lambda: router)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), TestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    base_url = f"http://{host}:{port}"
    try:
        status, submitted = _http_json(
            base_url,
            "POST",
            f"/api/topics/{TOPIC_ID}/regenerate/outline",
            {"mock": True},
        )
        assert status == 202
        job_id = submitted["job_id"]
        polled = _wait_for_job(base_url, job_id)
        assert polled["status"] == "SUCCEEDED"
        assert len(polled["result_revision_ids"]) == 1

        status, listing = _http_json(
            base_url,
            "GET",
            f"/api/jobs?topic_id={TOPIC_ID}",
        )
        assert status == 200
        assert any(job["job_id"] == job_id for job in listing["jobs"])

        queued = router.jobs.submit_regenerate_outline(
            TOPIC_ID,
            mock=True,
            auto_start=False,
        )
        status, cancelled = _http_json(
            base_url,
            "POST",
            f"/api/jobs/{queued.job_id}/cancel",
        )
        assert status == 200
        assert cancelled["status"] == "CANCELLED"

        status, invalid = _http_json(
            base_url,
            "POST",
            f"/api/topics/{TOPIC_ID}/regenerate/outline",
            {"mock": "yes"},
        )
        assert status == 400
        assert invalid["error"]["code"] == "VALIDATION_ERROR"
        assert "Traceback" not in json.dumps(invalid)

        status, missing = _http_json(
            base_url,
            "GET",
            "/api/jobs/job_missing",
        )
        assert status == 404
        assert missing["error"]["code"] == "NOT_FOUND"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def test_cli_parser_exposes_selective_and_job_commands() -> None:
    parser = build_parser()
    scene = parser.parse_args(
        [
            "regenerate",
            "scene",
            TOPIC_ID,
            "--scene",
            "scene_002",
            "--mock",
            "--max-attempts",
            "2",
        ]
    )
    validation = parser.parse_args(
        [
            "validate-artifact",
            TOPIC_ID,
            "--artifact-kind",
            "final_script",
            "--artifact-id",
            "final_script",
            "--revision",
            "rev_001",
        ]
    )
    jobs = parser.parse_args(["jobs", "status", "job_001"])

    assert scene.regenerate_kind == "scene"
    assert scene.scene == "scene_002"
    assert scene.max_attempts == 2
    assert validation.artifact_kind == "final_script"
    assert jobs.job_id == "job_001"
    with pytest.raises(SystemExit):
        parser.parse_args(
            [
                "regenerate",
                "outline",
                TOPIC_ID,
                "--max-attempts",
                "0",
            ]
        )


def _approved_revision_id(
    editor: ArtifactEditorService,
    artifact_ref: ArtifactRef,
) -> str:
    return editor.approval_store.load_approval(
        TOPIC_ID,
        artifact_ref,
    ).approved_revision_id


def _revision_ids(
    editor: ArtifactEditorService,
    artifact_ref: ArtifactRef,
) -> tuple[str, ...]:
    return tuple(
        revision.revision_id
        for revision in editor.revision_store.list_revisions(
            TOPIC_ID,
            artifact_ref,
        )
    )


def _wait_for_job(base_url: str, job_id: str) -> dict:
    deadline = time.monotonic() + 10
    payload: dict = {}
    while time.monotonic() < deadline:
        status, payload = _http_json(
            base_url,
            "GET",
            f"/api/jobs/{job_id}",
        )
        assert status == 200
        if payload["status"] in {
            "SUCCEEDED",
            "FAILED",
            "CANCELLED",
        }:
            return payload
        time.sleep(0.02)
    raise AssertionError(f"job did not finish: {payload}")


def _http_json(
    base_url: str,
    method: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, dict]:
    body = (
        json.dumps(payload).encode("utf-8")
        if payload is not None
        else None
    )
    request = Request(
        f"{base_url}{path}",
        data=body,
        method=method,
        headers=(
            {"Content-Type": "application/json; charset=utf-8"}
            if body is not None
            else {}
        ),
    )
    try:
        response = urlopen(request, timeout=10)
    except HTTPError as exc:
        response = exc
    with response:
        return (
            response.status,
            json.loads(response.read().decode("utf-8")),
        )


def _raise_unknown_topic(topic_id: str):
    raise ValueError(f"Unknown topic: {topic_id}")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _outline() -> dict:
    return {
        "topic": TOPIC_ID,
        "title": "Selective Demo",
        "language": "en",
        "target_duration_sec": 120,
        "style": "educational",
        "sections": [
            {
                "id": "section_001",
                "title": "Introduction",
                "purpose": "Introduce the verified topic.",
                "key_points": ["Verified first point."],
                "estimated_duration_sec": 120,
            }
        ],
    }


def _scene(scene_id: str, order: int, title: str) -> dict:
    return {
        "id": scene_id,
        "section_id": "section_001",
        "order": order,
        "title": title,
        "narration_goal": f"Explain {title.lower()}.",
        "narration": "",
        "duration_sec_estimate": 60,
        "visual_summary": f"Visuals for {title.lower()}.",
        "mood": "clear",
        "image_count": 2,
        "fact_claim_ids": ["fact_001"],
        "status": "planned",
    }


def _scenes() -> dict:
    return {
        "topic": TOPIC_ID,
        "scenes": [
            _scene("scene_001", 1, "Opening"),
            _scene("scene_002", 2, "Details"),
        ],
    }


def _scene_scripts() -> dict:
    return {
        "topic": TOPIC_ID,
        "scenes": [
            {
                "id": "scene_001",
                "title": "Opening",
                "narration": (
                    "The opening narration explains the verified local "
                    "topic and introduces its documented context."
                ),
                "word_count": 13,
                "estimated_duration_sec": 60,
                "status": "written",
            },
            {
                "id": "scene_002",
                "title": "Details",
                "narration": (
                    "The detailed narration connects the source evidence "
                    "to a clear educational conclusion."
                ),
                "word_count": 13,
                "estimated_duration_sec": 60,
                "status": "written",
            },
        ],
    }


def _final_script() -> str:
    return (
        "Title: Selective Demo\n\n"
        "Scene 1: Opening\n"
        "The opening narration explains the verified local topic and "
        "introduces its documented context.\n\n"
        "Scene 2: Details\n"
        "The detailed narration connects the source evidence to a clear "
        "educational conclusion.\n"
    )
