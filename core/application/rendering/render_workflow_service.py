"""Coordinate render execution and expose the status of generated video."""

from __future__ import annotations

import os
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping
from uuid import uuid4

from core.application.assets import ManualAssetService
from core.application.config.effective_spec_service import (
    effective_project_spec,
    effective_render_spec,
)
from core.application.jobs.resource_scheduler import ResourceScheduler
from core.application.operator import OperatorSettingsService
from core.application.rendering.render_plan_service import RenderPlanService
from core.application.rendering.render_store import RenderStore
from core.application.rendering.subtitle_service import SubtitleService
from core.application.workspace import TopicWorkspaceService
from core.domain.rendering import (
    MediaValidationReport,
    RenderJob,
    RenderManifest,
    RenderPlan,
    RenderProfile,
    RenderRequest,
    RenderedVideoRevision,
    SubtitleRevision,
)
from core.production.video import (
    FFmpegRunner,
    MediaToolResolver,
    MediaValidator,
    RenderCancelledError,
    RenderEngine,
    RenderExecutionError,
)
from exceptions.validation import ValidationError


class RenderWorkflowService:
    def __init__(
        self,
        *,
        workspace_service: TopicWorkspaceService | None = None,
        operator_settings: OperatorSettingsService | None = None,
        asset_service: ManualAssetService | None = None,
        plan_service: RenderPlanService | None = None,
        store: RenderStore | None = None,
        subtitle_service: SubtitleService | None = None,
        engine: RenderEngine | None = None,
        validator: MediaValidator | None = None,
        executor: ThreadPoolExecutor | None = None,
        scheduler: ResourceScheduler | None = None,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[str], str] | None = None,
    ) -> None:
        self.workspace = workspace_service or TopicWorkspaceService()
        self.operator_settings = operator_settings or OperatorSettingsService(
            base_dir=self.workspace.data_dir.parent
        )
        self.assets = asset_service or ManualAssetService(
            data_dir=self.workspace.data_dir,
            output_dir=self.workspace.output_dir,
            workspace_service=self.workspace,
        )
        self.plan_service = plan_service or RenderPlanService(
            workspace_service=self.workspace
        )
        self.store = store or RenderStore(self.workspace.output_dir)
        self.subtitle_service = subtitle_service or SubtitleService()
        if engine is None or validator is None:
            media_settings = self.operator_settings.get_settings()["settings"]
            ffmpeg_path = media_settings["ffmpeg_path"]
            ffprobe_path = media_settings.get("ffprobe_path", "ffprobe")
            resolution = MediaToolResolver(
                explicit_ffmpeg=ffmpeg_path,
                explicit_ffprobe=ffprobe_path,
            ).resolve()
            runner = FFmpegRunner(
                ffmpeg_path=resolution.ffmpeg_path or ffmpeg_path,
                ffprobe_path=(
                    resolution.ffprobe_path or ffprobe_path or _ffprobe_path(ffmpeg_path)
                ),
            )
            engine = engine or RenderEngine(runner)
            validator = validator or MediaValidator(runner)
        self.engine = engine
        self.validator = validator
        self._executor = executor
        self._scheduler = scheduler or (
            None if executor is not None else ResourceScheduler()
        )
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._id_factory = id_factory or _new_id
        self._futures: dict[str, Future[dict[str, Any]]] = {}
        self._lock = threading.Lock()

    def get_workspace(self, topic: str) -> dict[str, Any]:
        stored = self.store.workspace(topic)
        request = RenderRequest(topic=topic)
        blockers: list[str] = []
        plan: RenderPlan | None = None
        try:
            plan = self.plan_service.build(topic, request)
        except ValidationError as exc:
            blockers.append(str(exc))
        tools_ready = self.engine.runner.available()
        if not tools_ready:
            blockers.append("FFmpeg and ffprobe are unavailable")
        asset_listing = self.assets.list_assets(topic)
        music_assets = [
            {
                "asset_id": asset["asset_id"],
                "original_name": asset["original_name"],
                "size_bytes": asset["size_bytes"],
                "media": asset.get("media"),
            }
            for asset in asset_listing["assets"]
            if asset.get("kind") == "background_music"
            and asset.get("readable") is True
        ]
        return {
            **stored,
            "profiles": [RenderProfile().to_dict()],
            "defaults": request.to_dict(),
            "effective_spec": effective_render_spec(
                topic,
                request,
                data_dir=self.workspace.data_dir,
            ).to_dict(),
            "music_assets": music_assets,
            "readiness": {
                "ready": not blockers,
                "tools_ready": tools_ready,
                "plan_ready": plan is not None,
                "blockers": blockers,
                "estimated_duration_sec": (
                    plan.total_duration_sec if plan is not None else None
                ),
                "scene_count": len(plan.scenes) if plan is not None else 0,
            },
        }

    def effective_spec(
        self,
        topic: str,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        request = self._request(topic, payload)
        return effective_render_spec(
            topic,
            request,
            data_dir=self.workspace.data_dir,
        ).to_dict()

    def preview_plan(self, topic: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        return self.plan_service.build(
            topic,
            self._request(topic, payload),
        ).to_dict()

    def start(self, topic: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        request = self._request(topic, payload)
        plan = self.plan_service.build(topic, request)
        if not self.engine.runner.available():
            raise ValidationError(
                "FFmpeg and ffprobe are required to start a render"
            )
        job = self._new_job(plan)
        with self._lock:
            self.store.create_job(job, plan)
            if self._scheduler is not None:
                future = self._scheduler.submit(
                    job.job_id,
                    "render",
                    lambda: self._execute(job, plan),
                )
            else:
                if self._executor is None:
                    raise RuntimeError("render executor is unavailable")
                future = self._executor.submit(self._execute, job, plan)
            self._futures[job.job_id] = future
        return job.to_dict()

    def render_now(
        self,
        topic: str,
        payload: Mapping[str, Any],
        *,
        require_tools: bool = False,
    ) -> dict[str, Any]:
        request = self._request(topic, payload)
        plan = self.plan_service.build(topic, request)
        if require_tools and not self.engine.runner.available():
            raise ValidationError("FFmpeg and ffprobe are required to render")
        job = self._new_job(plan)
        self.store.create_job(job, plan)
        return self._execute(job, plan)

    def cancel(self, topic: str, job_id: str) -> dict[str, Any]:
        return self.store.request_cancel(topic, job_id, self._timestamp())

    def wait(self, job_id: str, timeout: float | None = None) -> dict[str, Any]:
        with self._lock:
            future = self._futures.get(job_id)
        if future is None:
            raise ValidationError(f"active render future not found: {job_id}")
        return future.result(timeout=timeout)

    def video_content(
        self,
        topic: str,
        revision_id: str | None = None,
    ) -> tuple[bytes, str]:
        return self.store.video_path(topic, revision_id).read_bytes(), "video/mp4"

    def video_path(self, topic: str, revision_id: str | None = None) -> Path:
        path = self.store.video_path(topic, revision_id)
        if path.suffix.lower() != ".mp4":
            raise ValidationError("rendered video must be an MP4 file")
        return path

    def open_video(
        self,
        topic: str,
        revision_id: str | None = None,
        *,
        opener: Callable[[str], Any] | None = None,
    ) -> dict[str, str]:
        path = self.video_path(topic, revision_id)
        self._open_path(path, opener)
        return {"status": "OPENED", "target": "video", "filename": path.name}

    def open_video_folder(
        self,
        topic: str,
        revision_id: str | None = None,
        *,
        opener: Callable[[str], Any] | None = None,
    ) -> dict[str, str]:
        path = self.video_path(topic, revision_id).parent
        self._open_path(path, opener)
        return {"status": "OPENED", "target": "folder", "filename": "final_video.mp4"}

    def subtitle_content(
        self,
        topic: str,
        revision_id: str | None = None,
    ) -> tuple[bytes, str]:
        return self.store.subtitle_path(topic, revision_id).read_bytes(), "application/x-subrip"

    def log(self, topic: str, job_id: str) -> dict[str, Any]:
        self.store.load_job(topic, job_id)
        return {"job_id": job_id, "log": self.store.read_log(topic, job_id)}

    @staticmethod
    def _open_path(
        path: Path,
        opener: Callable[[str], Any] | None,
    ) -> None:
        selected_opener = opener or getattr(os, "startfile", None)
        if selected_opener is None:
            raise ValidationError("opening rendered media is supported on Windows only")
        selected_opener(str(path))

    def _execute(self, job: RenderJob, plan: RenderPlan) -> dict[str, Any]:
        started_at = self._timestamp()
        running = replace(
            job,
            status="running",
            progress=0.05,
            current_stage="subtitles",
            started_at=started_at,
        )
        self.store.save_job(running)
        self.store.append_log(plan.topic, job.job_id, "Render started.")
        work_root = self.store.job_work_root(plan.topic, job.job_id)
        try:
            subtitle = self.subtitle_service.generate(plan, work_root)
            subtitle_path = work_root / subtitle.source_path
            running = replace(
                running,
                progress=0.15,
                current_stage="ffmpeg",
                completed_stages=("plan", "subtitles"),
            )
            self.store.save_job(running)
            execution = self.engine.render(
                plan,
                work_root,
                subtitle_path=subtitle_path,
                cancel_requested=lambda: self.store.cancellation_requested(
                    plan.topic,
                    job.job_id,
                ),
                resume=True,
            )
            self.store.append_log(
                plan.topic,
                job.job_id,
                execution.stderr_excerpt or "FFmpeg completed without stderr.",
            )
            running = replace(
                running,
                progress=0.85,
                current_stage="validation",
                completed_stages=("plan", "subtitles", "ffmpeg"),
            )
            self.store.save_job(running)
            video_id = self._id_factory("video")
            scene_paths = [
                work_root / "scenes" / f"{scene.scene_id}.mp4"
                for scene in plan.scenes
            ]
            validation = self.validator.validate(
                video_revision_id=video_id,
                output_path=execution.output_path,
                plan=plan,
                subtitle_revision=subtitle,
                subtitle_path=subtitle_path,
                scene_paths=scene_paths,
            )
            completed_at = self._timestamp()
            published_subtitle = replace(
                subtitle,
                source_path=(
                    Path("subtitles")
                    / subtitle.subtitle_revision_id
                    / "final.srt"
                ).as_posix(),
            )
            video_path = (
                Path("revisions") / video_id / "final_video.mp4"
            ).as_posix()
            manifest_path = (
                Path("revisions") / video_id / "render_manifest.json"
            ).as_posix()
            metrics = validation.metrics
            revision = RenderedVideoRevision(
                video_revision_id=video_id,
                topic=plan.topic,
                manifest_id=self._id_factory("render_manifest"),
                plan_sha256=plan.plan_sha256,
                final_script_revision_id=plan.final_script_revision_id,
                scene_revision_ids={
                    scene.scene_id: scene.scene_revision_id
                    for scene in plan.scenes
                },
                scene_script_revision_ids={
                    scene.scene_id: scene.scene_script_revision_id
                    for scene in plan.scenes
                },
                audio_revision_ids={
                    scene.scene_id: scene.audio_revision_id
                    for scene in plan.scenes
                },
                visual_revision_ids={
                    scene.scene_id: tuple(
                        item.asset_revision_id
                        for item in scene.visual_allocations
                        if item.asset_revision_id is not None
                    )
                    for scene in plan.scenes
                },
                profile=plan.request.profile,
                ffmpeg_version=execution.ffmpeg_version,
                command_manifest_path=manifest_path,
                output_path=video_path,
                output_sha256=validation.output_sha256,
                duration_sec=float(metrics.get("duration_sec") or plan.total_duration_sec),
                width=int(metrics.get("width") or plan.request.profile.width),
                height=int(metrics.get("height") or plan.request.profile.height),
                frame_rate=float(metrics.get("frame_rate") or plan.request.profile.fps),
                video_codec=str(metrics.get("video_codec") or "unknown"),
                audio_codec=str(metrics.get("audio_codec") or "unknown"),
                output_size_bytes=execution.output_path.stat().st_size,
                validation_state=validation.status,
                created_at=completed_at,
            )
            manifest = self._manifest(
                plan,
                revision,
                published_subtitle,
                execution,
                started_at,
                completed_at,
                validation,
            )
            self.store.publish_result(
                job_id=job.job_id,
                source_video_path=execution.output_path,
                source_subtitle_path=subtitle_path,
                video_revision=revision,
                subtitle_revision=published_subtitle,
                validation=validation,
                manifest=manifest,
            )
            final_status = "succeeded" if validation.valid else "failed"
            error = None if validation.valid else "; ".join(validation.errors)
            finished = replace(
                running,
                status=final_status,
                progress=1.0,
                current_stage=None,
                completed_stages=("plan", "subtitles", "ffmpeg", "validation"),
                completed_at=completed_at,
                error=error,
                rendered_video_revision_id=video_id,
            )
            self.store.save_job(finished)
            self.store.append_log(
                plan.topic,
                job.job_id,
                "Render validation " + validation.status + ".",
            )
            return finished.to_dict()
        except RenderCancelledError as exc:
            return self._finish_error(running, "cancelled", exc)
        except Exception as exc:
            return self._finish_error(running, "failed", exc)

    def _finish_error(
        self,
        job: RenderJob,
        status: str,
        exc: Exception,
    ) -> dict[str, Any]:
        completed_at = self._timestamp()
        message = str(exc) or exc.__class__.__name__
        command = (
            list(exc.command)
            if isinstance(exc, RenderExecutionError) and exc.command
            else None
        )
        exit_code = exc.exit_code if isinstance(exc, RenderExecutionError) else None
        stderr = exc.stderr if isinstance(exc, RenderExecutionError) else ""
        self.store.save_failure(
            job.topic,
            job.job_id,
            {
                "schema_version": 1,
                "status": status,
                "error_type": exc.__class__.__name__,
                "message": message,
                "command": command,
                "exit_code": exit_code,
                "stderr_excerpt": stderr[-8000:],
                "completed_at": completed_at,
            },
        )
        finished = replace(
            job,
            status=status,
            current_stage=None,
            completed_at=completed_at,
            error=message,
            cancellation_requested=(
                True if status == "cancelled" else job.cancellation_requested
            ),
        )
        self.store.save_job(finished)
        self.store.append_log(job.topic, job.job_id, f"Render {status}: {message}")
        return finished.to_dict()

    def _new_job(self, plan: RenderPlan) -> RenderJob:
        job_id = self._id_factory("render_job")
        return RenderJob(
            job_id=job_id,
            topic=plan.topic,
            plan_id=plan.plan_id,
            plan_sha256=plan.plan_sha256,
            status="queued",
            progress=0.0,
            current_stage="queued",
            completed_stages=(),
            cancellation_requested=False,
            log_path=(Path("jobs") / job_id / "log.txt").as_posix(),
            created_at=self._timestamp(),
        )

    def _request(self, topic: str, payload: Mapping[str, Any]) -> RenderRequest:
        if not isinstance(payload, Mapping):
            raise ValidationError("render request must be an object")
        allowed = {
            "profile_id",
            "fps",
            "motion_preset",
            "transition",
            "transition_duration_sec",
            "placeholder_mode",
            "burn_subtitles",
            "embed_subtitle_track",
            "background_music_asset_id",
            "music_volume",
            "ducking_db",
            "audio_fade_sec",
        }
        unknown = sorted(set(payload) - allowed)
        if unknown:
            raise ValidationError(
                "unknown render request fields: " + ", ".join(unknown)
            )
        profile_id = payload.get("profile_id", "youtube_1080p")
        if profile_id != "youtube_1080p":
            raise ValidationError("profile_id must be youtube_1080p")
        fps = payload.get("fps", 30.0)
        profile = RenderProfile(fps=fps)
        music_asset_id = payload.get("background_music_asset_id")
        music_path: str | None = None
        if music_asset_id not in (None, ""):
            if not isinstance(music_asset_id, str):
                raise ValidationError(
                    "background_music_asset_id must be a string or null"
                )
            asset = self.assets.get_asset(topic, music_asset_id)
            if asset.get("kind") != "background_music":
                raise ValidationError(
                    "background_music_asset_id must reference background music"
                )
            music_path = str(self.assets.asset_path(topic, asset))
        return RenderRequest(
            topic=topic,
            profile=profile,
            motion_preset=payload.get("motion_preset", "static"),
            transition=payload.get("transition", "none"),
            transition_duration_sec=payload.get("transition_duration_sec", 0.35),
            placeholder_mode=payload.get("placeholder_mode", False),
            burn_subtitles=payload.get("burn_subtitles", False),
            embed_subtitle_track=payload.get("embed_subtitle_track", True),
            background_music_path=music_path,
            music_volume=payload.get("music_volume", 0.12),
            ducking_db=payload.get("ducking_db", -12.0),
            audio_fade_sec=payload.get("audio_fade_sec", 0.5),
            requested_at=self._timestamp(),
        )

    def _manifest(
        self,
        plan: RenderPlan,
        revision: RenderedVideoRevision,
        subtitle: SubtitleRevision,
        execution,
        started_at: str,
        completed_at: str,
        validation: MediaValidationReport,
    ) -> RenderManifest:
        project_spec = effective_project_spec(
            plan.topic,
            data_dir=self.workspace.data_dir,
        )
        return RenderManifest(
            manifest_id=revision.manifest_id,
            topic=plan.topic,
            plan_id=plan.plan_id,
            plan_sha256=plan.plan_sha256,
            final_script_revision_id=plan.final_script_revision_id,
            scene_revision_ids=revision.scene_revision_ids,
            scene_script_revision_ids=revision.scene_script_revision_ids,
            audio_revision_ids=revision.audio_revision_ids,
            visual_revision_ids=revision.visual_revision_ids,
            profile=plan.request.profile,
            ffmpeg_version=execution.ffmpeg_version,
            commands=execution.commands,
            stage_timings_sec=dict(execution.stage_timings_sec),
            temporary_files=execution.temporary_files,
            output_path=revision.output_path,
            output_sha256=revision.output_sha256,
            duration_sec=revision.duration_sec,
            width=revision.width,
            height=revision.height,
            frame_rate=revision.frame_rate,
            video_codec=revision.video_codec,
            audio_codec=revision.audio_codec,
            output_size_bytes=revision.output_size_bytes,
            validation_state=revision.validation_state,
            subtitle_revision_id=subtitle.subtitle_revision_id,
            rendered_video_revision_id=revision.video_revision_id,
            exit_code=execution.exit_code,
            status="succeeded" if validation.valid else "failed",
            created_at=started_at,
            completed_at=completed_at,
            effective_project_spec=project_spec.to_dict(),
            effective_render_spec=plan.effective_render_spec,
        )

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00",
            "Z",
        )


def _ffprobe_path(ffmpeg_path: str) -> str:
    configured = Path(ffmpeg_path)
    if configured.parent != Path(".") or configured.is_absolute():
        name = "ffprobe.exe" if configured.suffix.casefold() == ".exe" else "ffprobe"
        return str(configured.with_name(name))
    return "ffprobe"


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"
