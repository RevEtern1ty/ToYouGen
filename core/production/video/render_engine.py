"""Render individual scenes, assemble the timeline and handle cancellation."""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.domain.rendering import RenderPlan, SceneRenderPlan, VisualAllocation
from core.infrastructure.storage.atomic import atomic_write_json, atomic_write_text
from core.production.video.ffmpeg_runner import CommandResult, FFmpegRunner
from exceptions.validation import ValidationError


CancelCheck = Callable[[], bool]


@dataclass(frozen=True)
class RenderExecutionResult:
    output_path: Path
    ffmpeg_version: str
    commands: tuple[tuple[str, ...], ...]
    stdout_excerpt: str
    stderr_excerpt: str
    stage_timings_sec: dict[str, float]
    temporary_files: tuple[str, ...]
    resumed_scene_ids: tuple[str, ...]
    exit_code: int


class RenderExecutionError(ValidationError):
    def __init__(
        self,
        message: str,
        *,
        command: tuple[str, ...] | None = None,
        exit_code: int | None = None,
        stderr: str = "",
    ) -> None:
        super().__init__(message)
        self.command = command
        self.exit_code = exit_code
        self.stderr = stderr


class RenderCancelledError(RenderExecutionError):
    pass


class RenderEngine:
    def __init__(self, runner: FFmpegRunner | None = None) -> None:
        self.runner = runner or FFmpegRunner()

    def render(
        self,
        plan: RenderPlan,
        work_root: Path,
        *,
        subtitle_path: Path | None = None,
        cancel_requested: CancelCheck | None = None,
        resume: bool = True,
    ) -> RenderExecutionResult:
        root = Path(work_root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise ValidationError("render work root is unavailable")
        cancel = cancel_requested or (lambda: False)
        commands: list[tuple[str, ...]] = []
        stdout: list[str] = []
        stderr: list[str] = []
        timings: dict[str, float] = {}
        temporary: list[str] = []
        resumed: list[str] = []
        ffmpeg_version = self.runner.version()
        scene_paths: list[Path] = []
        for scene in plan.scenes:
            self._check_cancel(cancel, f"before scene {scene.scene_id}")
            started = time.monotonic()
            scene_path = root / "scenes" / f"{scene.scene_id}.mp4"
            marker = scene_path.with_suffix(".complete.json")
            if resume and _completed_scene(marker, scene_path, plan.plan_sha256):
                resumed.append(scene.scene_id)
            else:
                scene_path.parent.mkdir(parents=True, exist_ok=True)
                scene_commands, scene_stdout, scene_stderr, scene_temp = (
                    self._render_scene(plan, scene, root, cancel)
                )
                commands.extend(scene_commands)
                stdout.extend(scene_stdout)
                stderr.extend(scene_stderr)
                temporary.extend(scene_temp)
                atomic_write_json(
                    marker,
                    {
                        "schema_version": 1,
                        "scene_id": scene.scene_id,
                        "plan_sha256": plan.plan_sha256,
                        "output_sha256": _sha256_file(scene_path),
                    },
                )
            scene_paths.append(scene_path)
            timings[f"scene:{scene.scene_id}"] = round(
                time.monotonic() - started,
                4,
            )
        self._check_cancel(cancel, "before final assembly")
        final_started = time.monotonic()
        use_subtitle_stage = bool(
            subtitle_path is not None
            and (
                plan.request.burn_subtitles
                or plan.request.embed_subtitle_track
            )
        )
        output_path = root / "final_video.mp4"
        assembly_path = (
            root / "assembled_video.mp4" if use_subtitle_stage else output_path
        )
        concat_path = root / "final-scenes.concat.txt"
        atomic_write_text(concat_path, _concat_manifest(scene_paths))
        temporary.append(str(concat_path))
        command = self._final_command(
            plan,
            concat_path,
            scene_paths,
            assembly_path,
        )
        result = self._execute(command, root)
        commands.append(result.arguments)
        stdout.append(result.stdout)
        stderr.append(result.stderr)
        _require_output(assembly_path, "assembled video")
        timings["final_assembly"] = round(time.monotonic() - final_started, 4)
        if use_subtitle_stage:
            self._check_cancel(cancel, "before subtitle mux")
            subtitle_started = time.monotonic()
            subtitle = _source_file(str(subtitle_path), "subtitle")
            subtitle_command = self._subtitle_command(
                plan,
                assembly_path,
                subtitle,
                output_path,
            )
            subtitle_result = self._execute(subtitle_command, root)
            commands.append(subtitle_result.arguments)
            stdout.append(subtitle_result.stdout)
            stderr.append(subtitle_result.stderr)
            _require_output(output_path, "subtitled final video")
            temporary.append(str(assembly_path))
            timings["subtitle_mux"] = round(
                time.monotonic() - subtitle_started,
                4,
            )
        atomic_write_json(
            root / "execution.json",
            {
                "schema_version": 1,
                "plan_id": plan.plan_id,
                "plan_sha256": plan.plan_sha256,
                "ffmpeg_version": ffmpeg_version,
                "commands": [list(item) for item in commands],
                "stdout_excerpt": _excerpt("\n".join(stdout)),
                "stderr_excerpt": _excerpt("\n".join(stderr)),
                "stage_timings_sec": timings,
                "temporary_files": temporary,
                "resumed_scene_ids": resumed,
                "exit_code": 0,
            },
        )
        return RenderExecutionResult(
            output_path=output_path,
            ffmpeg_version=ffmpeg_version,
            commands=tuple(commands),
            stdout_excerpt=_excerpt("\n".join(stdout)),
            stderr_excerpt=_excerpt("\n".join(stderr)),
            stage_timings_sec=timings,
            temporary_files=tuple(temporary),
            resumed_scene_ids=tuple(resumed),
            exit_code=0,
        )

    def _render_scene(
        self,
        plan: RenderPlan,
        scene: SceneRenderPlan,
        root: Path,
        cancel: CancelCheck,
    ) -> tuple[list[tuple[str, ...]], list[str], list[str], list[str]]:
        commands: list[tuple[str, ...]] = []
        stdout: list[str] = []
        stderr: list[str] = []
        temporary: list[str] = []
        segment_paths: list[Path] = []
        for index, allocation in enumerate(scene.visual_allocations, start=1):
            self._check_cancel(cancel, f"before visual {scene.scene_id}:{index}")
            segment = (
                root
                / "segments"
                / scene.scene_id
                / f"visual-{index:03d}.mp4"
            )
            segment.parent.mkdir(parents=True, exist_ok=True)
            command = self._visual_command(plan, allocation, segment)
            result = self._execute(command, root)
            commands.append(result.arguments)
            stdout.append(result.stdout)
            stderr.append(result.stderr)
            _require_output(segment, f"visual segment {scene.scene_id}:{index}")
            segment_paths.append(segment)
            temporary.append(str(segment))
        visual_concat = root / "segments" / scene.scene_id / "visuals.concat.txt"
        atomic_write_text(visual_concat, _concat_manifest(segment_paths))
        temporary.append(str(visual_concat))
        audio_path = _source_file(scene.audio_path, "approved scene audio")
        scene_path = root / "scenes" / f"{scene.scene_id}.mp4"
        command = self._scene_command(
            plan,
            scene,
            visual_concat,
            audio_path,
            scene_path,
        )
        result = self._execute(command, root)
        commands.append(result.arguments)
        stdout.append(result.stdout)
        stderr.append(result.stderr)
        _require_output(scene_path, f"scene video {scene.scene_id}")
        temporary.append(str(scene_path))
        return commands, stdout, stderr, temporary

    def _visual_command(
        self,
        plan: RenderPlan,
        allocation: VisualAllocation,
        output_path: Path,
    ) -> tuple[str, ...]:
        profile = plan.request.profile
        ffmpeg = self.runner.ffmpeg_executable()
        duration = _seconds(allocation.duration_sec)
        args: list[str] = [ffmpeg, "-y", "-hide_banner", "-loglevel", "warning"]
        if allocation.media_type == "placeholder":
            args.extend(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    (
                        f"color=c=0x253248:s={profile.width}x{profile.height}:"
                        f"r={_fps(profile.fps)}:d={duration}"
                    ),
                ]
            )
        else:
            source = _source_file(allocation.source_path, "approved visual")
            if allocation.media_type == "image":
                args.extend(["-loop", "1", "-i", str(source)])
            else:
                args.extend(["-stream_loop", "-1", "-i", str(source)])
        args.extend(
            [
                "-t",
                duration,
                "-an",
                "-vf",
                _visual_filter(allocation, plan),
                "-r",
                _fps(profile.fps),
                "-c:v",
                profile.video_codec,
                "-preset",
                profile.preset,
                "-crf",
                str(profile.crf),
                "-pix_fmt",
                profile.pixel_format,
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )
        return tuple(args)

    def _subtitle_command(
        self,
        plan: RenderPlan,
        input_path: Path,
        subtitle_path: Path,
        output_path: Path,
    ) -> tuple[str, ...]:
        profile = plan.request.profile
        args = [
            self.runner.ffmpeg_executable(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-i",
            str(input_path),
        ]
        if plan.request.embed_subtitle_track:
            args.extend(["-i", str(subtitle_path)])
        if plan.request.burn_subtitles:
            args.extend(
                [
                    "-vf",
                    f"subtitles=filename='{_subtitle_filter_path(subtitle_path)}'",
                    "-c:v",
                    profile.video_codec,
                    "-preset",
                    profile.preset,
                    "-crf",
                    str(profile.crf),
                    "-pix_fmt",
                    profile.pixel_format,
                ]
            )
        else:
            args.extend(["-c:v", "copy"])
        args.extend(["-map", "0:v:0", "-map", "0:a:0", "-c:a", "copy"])
        if plan.request.embed_subtitle_track:
            args.extend(
                [
                    "-map",
                    "1:0",
                    "-c:s",
                    "mov_text",
                    "-metadata:s:s:0",
                    "language=rus",
                ]
            )
        args.extend(["-movflags", "+faststart", str(output_path)])
        return tuple(args)

    def _scene_command(
        self,
        plan: RenderPlan,
        scene: SceneRenderPlan,
        visual_concat: Path,
        audio_path: Path,
        output_path: Path,
    ) -> tuple[str, ...]:
        profile = plan.request.profile
        duration = _seconds(scene.target_duration_sec)
        fade = min(plan.request.audio_fade_sec, scene.target_duration_sec / 4.0)
        audio_filter = (
            f"afade=t=in:st=0:d={_seconds(fade)},"
            f"afade=t=out:st={_seconds(max(0.0, scene.target_duration_sec - fade))}:"
            f"d={_seconds(fade)},"
            "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95"
        )
        return (
            self.runner.ffmpeg_executable(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(visual_concat),
            "-i",
            str(audio_path),
            "-t",
            duration,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            audio_filter,
            "-c:a",
            profile.audio_codec,
            "-b:a",
            f"{profile.audio_bitrate_kbps}k",
            "-ar",
            str(profile.audio_sample_rate_hz),
            "-ac",
            str(profile.audio_channels),
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        )

    def _final_command(
        self,
        plan: RenderPlan,
        concat_path: Path,
        scene_paths: list[Path],
        output_path: Path,
    ) -> tuple[str, ...]:
        profile = plan.request.profile
        if any(scene.transition == "crossfade" for scene in plan.scenes[1:]):
            return self._crossfade_command(plan, scene_paths, output_path)
        args = [
            self.runner.ffmpeg_executable(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_path),
        ]
        music = plan.request.background_music_path
        if music is None:
            args.extend(["-c", "copy"])
        else:
            music_path = _source_file(music, "background music")
            attenuation = plan.request.music_volume * math.pow(
                10.0,
                plan.request.ducking_db / 20.0,
            )
            fade = min(plan.request.audio_fade_sec, plan.total_duration_sec / 4.0)
            filter_value = (
                f"[1:a]aloop=loop=-1:size=2147483647,volume={attenuation:.6f},"
                f"afade=t=in:st=0:d={_seconds(fade)},"
                f"afade=t=out:st={_seconds(max(0.0, plan.total_duration_sec - fade))}:"
                f"d={_seconds(fade)}[music];"
                "[0:a][music]amix=inputs=2:duration=first:normalize=0,"
                "loudnorm=I=-16:TP=-1.5:LRA=11,alimiter=limit=0.95[aout]"
            )
            args.extend(
                [
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(music_path),
                    "-filter_complex",
                    filter_value,
                    "-map",
                    "0:v:0",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    profile.audio_codec,
                    "-b:a",
                    f"{profile.audio_bitrate_kbps}k",
                    "-t",
                    _seconds(plan.total_duration_sec),
                ]
            )
        args.extend(["-movflags", "+faststart", str(output_path)])
        return tuple(args)

    def _crossfade_command(
        self,
        plan: RenderPlan,
        scene_paths: list[Path],
        output_path: Path,
    ) -> tuple[str, ...]:
        if len(scene_paths) < 2:
            raise ValidationError("crossfade requires at least two scenes")
        profile = plan.request.profile
        args = [
            self.runner.ffmpeg_executable(),
            "-y",
            "-hide_banner",
            "-loglevel",
            "warning",
        ]
        for path in scene_paths:
            args.extend(["-i", str(path)])
        filters: list[str] = []
        video_label = "0:v"
        audio_label = "0:a"
        for index, scene in enumerate(plan.scenes[1:], start=1):
            if scene.transition != "crossfade":
                raise ValidationError(
                    "mixed final transition modes are not supported"
                )
            duration = _seconds(scene.transition_duration_sec)
            offset = _seconds(scene.start_sec)
            next_video = f"vxf{index}"
            next_audio = f"axf{index}"
            filters.append(
                f"[{video_label}][{index}:v]xfade=transition=fade:"
                f"duration={duration}:offset={offset}[{next_video}]"
            )
            filters.append(
                f"[{audio_label}][{index}:a]acrossfade=d={duration}:"
                f"c1=tri:c2=tri[{next_audio}]"
            )
            video_label = next_video
            audio_label = next_audio
        total_duration = _seconds(plan.total_duration_sec)
        filters.extend(
            [
                f"[{video_label}]tpad=stop_mode=clone:stop_duration={total_duration},"
                f"trim=duration={total_duration},setpts=PTS-STARTPTS[vout]",
                f"[{audio_label}]apad=whole_dur={total_duration},"
                f"atrim=duration={total_duration},asetpts=PTS-STARTPTS[atrim]",
            ]
        )
        video_label = "vout"
        audio_label = "atrim"
        music = plan.request.background_music_path
        if music is not None:
            music_path = _source_file(music, "background music")
            music_index = len(scene_paths)
            args.extend(["-stream_loop", "-1", "-i", str(music_path)])
            attenuation = plan.request.music_volume * math.pow(
                10.0,
                plan.request.ducking_db / 20.0,
            )
            fade = min(plan.request.audio_fade_sec, plan.total_duration_sec / 4.0)
            filters.extend(
                [
                    f"[{music_index}:a]aloop=loop=-1:size=2147483647,"
                    f"volume={attenuation:.6f},"
                    f"afade=t=in:st=0:d={_seconds(fade)},"
                    f"afade=t=out:st={_seconds(max(0.0, plan.total_duration_sec - fade))}:"
                    f"d={_seconds(fade)}[music]",
                    f"[{audio_label}][music]amix=inputs=2:duration=first:normalize=0,"
                    "loudnorm=I=-16:TP=-1.5:LRA=11,"
                    "alimiter=limit=0.95[aout]",
                ]
            )
            audio_label = "aout"
        args.extend(
            [
                "-filter_complex",
                ";".join(filters),
                "-map",
                f"[{video_label}]",
                "-map",
                f"[{audio_label}]",
                "-c:v",
                profile.video_codec,
                "-preset",
                profile.preset,
                "-crf",
                str(profile.crf),
                "-pix_fmt",
                profile.pixel_format,
                "-c:a",
                profile.audio_codec,
                "-b:a",
                f"{profile.audio_bitrate_kbps}k",
                "-ar",
                str(profile.audio_sample_rate_hz),
                "-ac",
                str(profile.audio_channels),
                "-t",
                _seconds(plan.total_duration_sec),
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )
        return tuple(args)

    def _execute(self, command: tuple[str, ...], cwd: Path) -> CommandResult:
        result = self.runner.run(command, cwd=cwd)
        if result.exit_code != 0:
            detail = _excerpt(result.stderr.strip() or result.stdout.strip())
            raise RenderExecutionError(
                "FFmpeg stage failed"
                + (f": {detail}" if detail else ""),
                command=result.arguments,
                exit_code=result.exit_code,
                stderr=result.stderr,
            )
        return result

    @staticmethod
    def _check_cancel(cancel: CancelCheck, stage: str) -> None:
        if cancel():
            raise RenderCancelledError(f"render cancelled {stage}")


def _visual_filter(allocation: VisualAllocation, plan: RenderPlan) -> str:
    profile = plan.request.profile
    size = f"{profile.width}x{profile.height}"
    base = (
        f"scale={profile.width}:{profile.height}:"
        "force_original_aspect_ratio=decrease,"
        f"pad={profile.width}:{profile.height}:(ow-iw)/2:(oh-ih)/2:color=0x253248,"
        "setsar=1"
    )
    if allocation.media_type == "placeholder" or allocation.effect == "static":
        return f"{base},fps={_fps(profile.fps)}"
    frames = max(1, round(allocation.duration_sec * profile.fps))
    if allocation.effect == "slow_zoom":
        zoom_step = f"{0.08 / frames:.8f}".rstrip("0").rstrip(".")
        return (
            f"{base},zoompan=z='min(zoom+{zoom_step},1.08)':"
            f"d={frames}:s={size}:fps={_fps(profile.fps)}"
        )
    return (
        f"{base},zoompan=z=1.05:x='min(iw-iw/zoom,on/{frames}*(iw-iw/zoom))':"
        f"y='(ih-ih/zoom)/2':d={frames}:s={size}:fps={_fps(profile.fps)}"
    )


def _source_file(value: str | None, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{label} path is missing")
    path = Path(value).resolve()
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValidationError(f"{label} file is missing or empty: {path}")
    return path


def _require_output(path: Path, label: str) -> None:
    if not path.is_file() or path.stat().st_size <= 0:
        raise RenderExecutionError(f"FFmpeg did not create {label}: {path}")


def _completed_scene(marker: Path, output: Path, plan_sha256: str) -> bool:
    if not marker.is_file() or not output.is_file() or output.stat().st_size <= 0:
        return False
    try:
        value = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    return bool(
        isinstance(value, dict)
        and value.get("plan_sha256") == plan_sha256
        and value.get("output_sha256") == _sha256_file(output)
    )


def _concat_manifest(paths: list[Path]) -> str:
    if not paths:
        raise ValidationError("concat manifest requires at least one file")
    return "".join(f"file '{_concat_escape(path)}'\n" for path in paths)


def _concat_escape(path: Path) -> str:
    value = path.resolve().as_posix()
    if any(character in value for character in ("\r", "\n", "\x00")):
        raise ValidationError("concat path contains an unsafe character")
    return value.replace("'", "'\\''")


def _subtitle_filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    if any(character in value for character in ("\r", "\n", "\x00")):
        raise ValidationError("subtitle path contains an unsafe character")
    return value.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _seconds(value: float) -> str:
    return f"{float(value):.4f}".rstrip("0").rstrip(".") or "0"


def _fps(value: float) -> str:
    return f"{float(value):.3f}".rstrip("0").rstrip(".")


def _excerpt(value: str, limit: int = 8000) -> str:
    compact = value.strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 16] + "\n...[truncated]"
