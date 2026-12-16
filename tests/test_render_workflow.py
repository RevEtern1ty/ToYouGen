"""Exercise rendering from plan creation through output review."""

from __future__ import annotations

import hashlib
import io
import wave
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.application.rendering import RenderStore, RenderWorkflowService
from core.domain.config.generation_config import GenerationConfig
from core.domain.production_spec import EffectiveProjectSpec, EffectiveRenderSpec
from core.domain.rendering import (
    MediaValidationReport,
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from core.production.video import RenderExecutionError, RenderExecutionResult
from exceptions.validation import ValidationError
from ui.backend.workspace_api import ROUTES, WorkspaceApi


NOW = datetime(2026, 7, 31, tzinfo=timezone.utc)
SHA = hashlib.sha256(b"fixture").hexdigest()


class _Ids:
    def __init__(self) -> None:
        self.value = 0

    def __call__(self, prefix: str) -> str:
        self.value += 1
        return f"{prefix}_{self.value:04d}"


class _PlanService:
    def __init__(self, plan: RenderPlan) -> None:
        self.plan = plan

    def build(self, topic, request):
        assert topic == self.plan.topic
        assert request.topic == topic
        return self.plan


class _Runner:
    def available(self) -> bool:
        return True


class _Engine:
    def __init__(self, *, fail: bool = False) -> None:
        self.runner = _Runner()
        self.fail = fail

    def render(self, plan, work_root, *, subtitle_path, cancel_requested, resume):
        assert subtitle_path.is_file()
        assert resume is True
        if cancel_requested():
            raise AssertionError("unexpected cancellation")
        if self.fail:
            raise RenderExecutionError(
                "planned FFmpeg failure",
                command=("ffmpeg", "-i", "input", "output"),
                exit_code=7,
                stderr="fixture stderr",
            )
        scene_root = work_root / "scenes"
        scene_root.mkdir(parents=True, exist_ok=True)
        scene_paths = []
        for scene in plan.scenes:
            scene_path = scene_root / f"{scene.scene_id}.mp4"
            scene_path.write_bytes(b"scene")
            scene_paths.append(scene_path)
        output = work_root / "final_video.mp4"
        output.write_bytes(b"rendered video")
        return RenderExecutionResult(
            output_path=output,
            ffmpeg_version="ffmpeg version fixture",
            commands=(("ffmpeg", "-i", "input", str(output)),),
            stdout_excerpt="",
            stderr_excerpt="fixture warning",
            stage_timings_sec={"final_assembly": 0.2},
            temporary_files=tuple(str(path) for path in scene_paths),
            resumed_scene_ids=(),
            exit_code=0,
        )


class _Validator:
    def __init__(self, *, valid: bool = True) -> None:
        self.valid = valid

    def validate(
        self,
        *,
        video_revision_id,
        output_path,
        plan,
        subtitle_revision,
        subtitle_path,
        scene_paths,
    ):
        assert subtitle_path.is_file()
        assert all(path.is_file() for path in scene_paths)
        errors = () if self.valid else ("planned validation failure",)
        return MediaValidationReport(
            video_revision_id=video_revision_id,
            output_sha256=hashlib.sha256(output_path.read_bytes()).hexdigest(),
            status="passed" if self.valid else "failed",
            valid=self.valid,
            errors=errors,
            warnings=(),
            checks={"fixture": self.valid},
            metrics={
                "duration_sec": plan.total_duration_sec,
                "width": 1920,
                "height": 1080,
                "frame_rate": 30.0,
                "video_codec": "h264",
                "audio_codec": "aac",
            },
            ffprobe_version="ffprobe version fixture",
            subtitle_revision_id=subtitle_revision.subtitle_revision_id,
            created_at=NOW.isoformat(),
        )


def _plan(tmp_path: Path) -> RenderPlan:
    audio = tmp_path / "approved.wav"
    visual = tmp_path / "approved.png"
    audio.write_bytes(b"audio")
    visual.write_bytes(b"visual")
    text = "Approved narration."
    subtitle = SubtitleSegment(
        sequence=1,
        scene_id="scene_one",
        start_sec=0.0,
        end_sec=4.0,
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        timing_source="scene_duration",
    )
    scene = SceneRenderPlan(
        scene_id="scene_one",
        scene_revision_id="rev_scene",
        scene_script_revision_id="rev_script",
        audio_revision_id="audio_revision",
        audio_sha256=SHA,
        audio_path=str(audio),
        start_sec=0.0,
        end_sec=4.0,
        target_duration_sec=4.0,
        visual_allocations=(
            VisualAllocation(
                slot_kind="primary",
                media_type="image",
                asset_revision_id="visual_revision",
                content_sha256=SHA,
                source_path=str(visual),
                start_sec=0.0,
                end_sec=4.0,
                duration_sec=4.0,
                effect="static",
            ),
        ),
        subtitle_segments=(subtitle,),
        transition="none",
        transition_duration_sec=0.0,
    )
    request = RenderRequest(topic="render_demo")
    project_spec = EffectiveProjectSpec.from_config(
        "render_demo",
        GenerationConfig.from_dict({}),
    )
    render_spec = EffectiveRenderSpec.from_request(
        project_spec,
        request,
        max_duration_sec=600,
    )
    return RenderPlan(
        topic="render_demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scene_plan",
        request=request,
        scenes=(scene,),
        total_duration_sec=4.0,
        created_at=NOW.isoformat(),
        effective_render_spec=render_spec.to_dict(),
    )


def _service(
    tmp_path: Path,
    *,
    engine: _Engine | None = None,
    validator: _Validator | None = None,
) -> RenderWorkflowService:
    workspace = SimpleNamespace(
        data_dir=tmp_path / "data",
        output_dir=tmp_path / "output",
    )
    plan = _plan(tmp_path)
    return RenderWorkflowService(
        workspace_service=workspace,
        plan_service=_PlanService(plan),
        store=RenderStore(workspace.output_dir),
        engine=engine or _Engine(),
        validator=validator or _Validator(),
        clock=lambda: NOW,
        id_factory=_Ids(),
    )


def test_render_workflow_publishes_immutable_video_subtitle_and_manifest(tmp_path: Path) -> None:
    service = _service(tmp_path)
    job = service.render_now("render_demo", {})
    workspace = service.store.workspace("render_demo")
    video, content_type = service.video_content("render_demo")
    subtitle, subtitle_type = service.subtitle_content("render_demo")

    assert job["status"] == "succeeded"
    assert job["progress"] == 1.0
    assert workspace["current_video_revision"]["video_revision_id"] == job[
        "rendered_video_revision_id"
    ]
    assert workspace["validation"]["valid"] is True
    assert workspace["manifest"]["commands"][0][0] == "ffmpeg"
    assert workspace["manifest"]["output_sha256"] == workspace[
        "current_video_revision"
    ]["output_sha256"]
    assert workspace["manifest"]["duration_sec"] == 4.0
    assert workspace["manifest"]["video_codec"] == "h264"
    assert workspace["manifest"]["audio_codec"] == "aac"
    assert workspace["manifest"]["validation_state"] == "passed"
    assert workspace["manifest"]["effective_project_spec"]["spec_sha256"]
    assert workspace["manifest"]["effective_render_spec"]["spec_sha256"]
    assert video == b"rendered video"
    assert content_type == "video/mp4"
    assert b"Approved narration." in subtitle
    assert subtitle_type == "application/x-subrip"


def test_rendered_video_can_only_open_published_media_or_its_folder(tmp_path: Path) -> None:
    service = _service(tmp_path)
    job = service.render_now("render_demo", {})
    opened: list[str] = []

    video_result = service.open_video("render_demo", opener=opened.append)
    folder_result = service.open_video_folder("render_demo", opener=opened.append)

    assert video_result == {
        "status": "OPENED",
        "target": "video",
        "filename": "final_video.mp4",
    }
    assert folder_result["target"] == "folder"
    assert Path(opened[0]).name == "final_video.mp4"
    assert Path(opened[1]).name == job["rendered_video_revision_id"]
    with pytest.raises(ValidationError, match="video revision"):
        service.open_video("render_demo", "rev_unknown", opener=opened.append)


def test_failed_ffmpeg_job_keeps_failure_command_and_log(tmp_path: Path) -> None:
    service = _service(tmp_path, engine=_Engine(fail=True))
    job = service.render_now("render_demo", {})
    job_root = service.store.job_work_root("render_demo", job["job_id"]).parent

    assert job["status"] == "failed"
    failure = service.store._read_json(job_root / "failure.json", "failure")
    assert failure["exit_code"] == 7
    assert failure["command"] == ["ffmpeg", "-i", "input", "output"]
    assert "fixture stderr" in failure["stderr_excerpt"]
    assert "planned FFmpeg failure" in (job_root / "log.txt").read_text(
        encoding="utf-8"
    )


def test_failed_media_validation_is_history_but_not_current(tmp_path: Path) -> None:
    service = _service(tmp_path, validator=_Validator(valid=False))
    job = service.render_now("render_demo", {})
    workspace = service.store.workspace("render_demo")

    assert job["status"] == "failed"
    assert len(workspace["video_revisions"]) == 1
    assert workspace["current_video_revision"] is None
    assert workspace["video_revisions"][0]["validation_state"] == "failed"


def test_cancel_request_is_persisted_for_active_job(tmp_path: Path) -> None:
    service = _service(tmp_path)
    plan = service.plan_service.plan
    job = service._new_job(plan)
    service.store.create_job(job, plan)

    cancelled = service.cancel("render_demo", job.job_id)

    assert cancelled["status"] == "cancelling"
    assert service.store.cancellation_requested("render_demo", job.job_id) is True


def test_async_start_returns_pollable_job_and_waits_for_completion(tmp_path: Path) -> None:
    service = _service(tmp_path)

    queued = service.start("render_demo", {})
    completed = service.wait(queued["job_id"], timeout=5)

    assert queued["status"] == "queued"
    assert completed["status"] == "succeeded"
    assert service.store.load_job("render_demo", queued["job_id"])["status"] == "succeeded"


def test_background_music_is_selected_by_imported_asset_id(tmp_path: Path) -> None:
    service = _service(tmp_path)
    (service.workspace.data_dir / "render_demo").mkdir(parents=True)
    stream = io.BytesIO()
    with wave.open(stream, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(8000)
        audio.writeframes(b"\x00\x00" * 800)
    asset = service.assets.import_asset(
        "render_demo",
        kind="background_music",
        filename="licensed.wav",
        content=stream.getvalue(),
    )

    request = service._request(
        "render_demo",
        {"background_music_asset_id": asset["asset_id"]},
    )
    workspace = service.get_workspace("render_demo")

    assert Path(request.background_music_path).is_file()
    assert workspace["music_assets"][0]["asset_id"] == asset["asset_id"]


def test_render_api_routes_map_workspace_plan_start_cancel_and_log() -> None:
    calls: list[tuple] = []

    class RenderingApi:
        def get_workspace(self, topic):
            calls.append(("workspace", topic))
            return {"topic": topic}

        def preview_plan(self, topic, payload):
            calls.append(("plan", topic, payload))
            return {"plan_id": "render_plan_fixture"}

        def start(self, topic, payload):
            calls.append(("start", topic, payload))
            return {"job_id": "render_job_fixture"}

        def cancel(self, topic, job_id):
            calls.append(("cancel", topic, job_id))
            return {"status": "cancelling"}

        def log(self, topic, job_id):
            calls.append(("log", topic, job_id))
            return {"log": "fixture"}

        def open_video(self, topic, revision_id):
            calls.append(("open_video", topic, revision_id))
            return {"status": "OPENED", "target": "video"}

        def open_video_folder(self, topic, revision_id):
            calls.append(("open_folder", topic, revision_id))
            return {"status": "OPENED", "target": "folder"}

    router = object.__new__(WorkspaceApi)
    router.rendering = RenderingApi()
    workspace, workspace_status = router._execute(
        "render",
        {"topic_id": "demo"},
        {},
        lambda: {},
        lambda: b"",
    )
    planned, plan_status = router._execute(
        "render_plan",
        {"topic_id": "demo"},
        {},
        lambda: {"motion_preset": "slow_zoom"},
        lambda: b"",
    )
    started, start_status = router._execute(
        "render_start",
        {"topic_id": "demo"},
        {},
        lambda: {"fps": 30},
        lambda: b"",
    )
    cancelled, cancel_status = router._execute(
        "render_cancel",
        {"topic_id": "demo", "job_id": "render_job_fixture"},
        {},
        lambda: {},
        lambda: b"",
    )
    logged, log_status = router._execute(
        "render_job_log",
        {"topic_id": "demo", "job_id": "render_job_fixture"},
        {},
        lambda: {},
        lambda: b"",
    )
    opened, opened_status = router._execute(
        "render_video_open",
        {"topic_id": "demo"},
        {},
        lambda: {"revision_id": "video_rev_fixture"},
        lambda: b"",
    )
    folder, folder_status = router._execute(
        "render_video_folder_open",
        {"topic_id": "demo"},
        {},
        lambda: {},
        lambda: b"",
    )

    actions = {route.action for route in ROUTES if route.action.startswith("render")}
    assert {
        "render",
        "render_plan",
        "render_start",
        "render_cancel",
        "render_job_log",
        "render_video_current",
        "render_video_revision",
        "render_video_open",
        "render_video_folder_open",
        "render_subtitle_current",
        "render_subtitle_revision",
    } <= actions
    assert (workspace, workspace_status) == ({"topic": "demo"}, 200)
    assert (planned, plan_status) == ({"plan_id": "render_plan_fixture"}, 200)
    assert (started, start_status) == ({"job_id": "render_job_fixture"}, 202)
    assert (cancelled, cancel_status) == ({"status": "cancelling"}, 200)
    assert (logged, log_status) == ({"log": "fixture"}, 200)
    assert (opened, opened_status) == ({"status": "OPENED", "target": "video"}, 200)
    assert (folder, folder_status) == ({"status": "OPENED", "target": "folder"}, 200)
    assert calls[-2:] == [
        ("open_video", "demo", "video_rev_fixture"),
        ("open_folder", "demo", None),
    ]
