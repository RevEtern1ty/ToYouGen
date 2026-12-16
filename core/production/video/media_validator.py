"""Check rendered streams and intermediate media against the render plan."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Sequence

from core.domain.rendering import (
    MediaValidationReport,
    RenderPlan,
    SubtitleRevision,
)
from core.production.video.ffmpeg_runner import FFmpegRunner
from exceptions.validation import ValidationError


LoudnessProbe = Callable[[Path], dict[str, float]]


class MediaValidator:
    def __init__(
        self,
        runner: FFmpegRunner | None = None,
        *,
        loudness_probe: LoudnessProbe | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.runner = runner or FFmpegRunner()
        self._loudness_probe = loudness_probe or self._probe_loudness
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def validate(
        self,
        *,
        video_revision_id: str,
        output_path: Path,
        plan: RenderPlan,
        subtitle_revision: SubtitleRevision,
        subtitle_path: Path,
        scene_paths: Sequence[Path],
    ) -> MediaValidationReport:
        path = Path(output_path).resolve()
        if not path.is_file():
            raise ValidationError(f"rendered video is missing: {path}")
        if path.stat().st_size <= 0:
            raise ValidationError(f"rendered video is empty: {path}")
        output_sha256 = _sha256_file(path)
        checks: dict[str, bool] = {
            "file_exists": True,
            "nonzero_size": True,
            "valid_container": False,
            "h264_video": False,
            "aac_audio": False,
            "expected_resolution": False,
            "expected_aspect_ratio": False,
            "expected_frame_rate": False,
            "expected_duration": False,
            "audio_stream": False,
            "audio_sync": False,
            "scene_intermediates": _scene_intermediates_ready(
                scene_paths,
                len(plan.scenes),
            ),
            "subtitle_artifact": _subtitle_ready(
                subtitle_path,
                subtitle_revision,
            ),
            "subtitle_track": not plan.request.embed_subtitle_track,
            "checksum": True,
            "loudness": False,
            "true_peak": False,
        }
        errors: list[str] = []
        warnings: list[str] = []
        metrics: dict[str, Any] = {
            "output_size_bytes": path.stat().st_size,
            "output_sha256": output_sha256,
            "expected_duration_sec": plan.total_duration_sec,
            "expected_width": plan.request.profile.width,
            "expected_height": plan.request.profile.height,
            "expected_frame_rate": plan.request.profile.fps,
            "scene_count": len(plan.scenes),
        }
        try:
            ffprobe_version = self.runner.probe_version()
        except ValidationError as exc:
            ffprobe_version = "unavailable"
            errors.append(f"ffprobe version unavailable: {exc}")
        try:
            probe = self.runner.probe(path)
        except ValidationError as exc:
            errors.append(f"media probe failed: {exc}")
            probe = None
        if probe is not None:
            self._evaluate_probe(
                probe,
                plan,
                checks,
                metrics,
                warnings,
            )
        try:
            loudness = self._loudness_probe(path)
        except ValidationError as exc:
            errors.append(f"loudness probe failed: {exc}")
        else:
            integrated = loudness.get("integrated_lufs")
            true_peak = loudness.get("true_peak_dbfs")
            metrics["integrated_lufs"] = integrated
            metrics["true_peak_dbfs"] = true_peak
            checks["loudness"] = bool(
                isinstance(integrated, (int, float))
                and not isinstance(integrated, bool)
                and -18.0 <= float(integrated) <= -14.0
            )
            checks["true_peak"] = bool(
                isinstance(true_peak, (int, float))
                and not isinstance(true_peak, bool)
                and float(true_peak) <= -1.0
            )
        for key, passed in checks.items():
            if not passed:
                errors.append(_check_error(key))
        errors = list(dict.fromkeys(errors))
        status = "failed" if errors else ("warning" if warnings else "passed")
        return MediaValidationReport(
            video_revision_id=video_revision_id,
            output_sha256=output_sha256,
            status=status,
            valid=status != "failed",
            errors=tuple(errors),
            warnings=tuple(warnings),
            checks=checks,
            metrics=metrics,
            ffprobe_version=ffprobe_version,
            subtitle_revision_id=subtitle_revision.subtitle_revision_id,
            created_at=self._timestamp(),
        )

    @staticmethod
    def _evaluate_probe(
        probe: dict[str, Any],
        plan: RenderPlan,
        checks: dict[str, bool],
        metrics: dict[str, Any],
        warnings: list[str],
    ) -> None:
        streams = probe.get("streams")
        format_value = probe.get("format")
        if not isinstance(streams, list) or not isinstance(format_value, dict):
            warnings.append("ffprobe response is missing streams or format")
            return
        video = next(
            (item for item in streams if isinstance(item, dict) and item.get("codec_type") == "video"),
            None,
        )
        audio = next(
            (item for item in streams if isinstance(item, dict) and item.get("codec_type") == "audio"),
            None,
        )
        subtitle = next(
            (item for item in streams if isinstance(item, dict) and item.get("codec_type") == "subtitle"),
            None,
        )
        format_name = str(format_value.get("format_name") or "")
        checks["valid_container"] = bool(
            {"mp4", "mov"} & {item.strip() for item in format_name.split(",")}
        )
        metrics["format_name"] = format_name
        duration = _number(format_value.get("duration"))
        if duration is None and isinstance(video, dict):
            duration = _number(video.get("duration"))
        metrics["duration_sec"] = duration
        duration_tolerance = max(0.25, 3.0 / plan.request.profile.fps)
        checks["expected_duration"] = bool(
            duration is not None
            and abs(duration - plan.total_duration_sec) <= duration_tolerance
        )
        if isinstance(video, dict):
            width = _integer(video.get("width"))
            height = _integer(video.get("height"))
            frame_rate = _frame_rate(
                video.get("avg_frame_rate") or video.get("r_frame_rate")
            )
            video_codec = str(video.get("codec_name") or "").casefold()
            metrics.update(
                {
                    "width": width,
                    "height": height,
                    "frame_rate": frame_rate,
                    "video_codec": video_codec,
                }
            )
            checks["h264_video"] = video_codec == "h264"
            checks["expected_resolution"] = (
                width == plan.request.profile.width
                and height == plan.request.profile.height
            )
            checks["expected_aspect_ratio"] = bool(
                width
                and height
                and abs(
                    width / height
                    - plan.request.profile.width / plan.request.profile.height
                )
                <= 0.001
            )
            checks["expected_frame_rate"] = bool(
                frame_rate is not None
                and abs(frame_rate - plan.request.profile.fps) <= 0.05
            )
        if isinstance(audio, dict):
            audio_codec = str(audio.get("codec_name") or "").casefold()
            audio_duration = _number(audio.get("duration"))
            metrics["audio_codec"] = audio_codec
            metrics["audio_duration_sec"] = audio_duration
            checks["audio_stream"] = True
            checks["aac_audio"] = audio_codec == "aac"
            checks["audio_sync"] = bool(
                duration is not None
                and (
                    audio_duration is None
                    or abs(duration - audio_duration) <= duration_tolerance
                )
            )
        checks["subtitle_track"] = bool(
            not plan.request.embed_subtitle_track
            or (
                isinstance(subtitle, dict)
                and str(subtitle.get("codec_name") or "").casefold()
                in {"mov_text", "subrip", "srt"}
            )
        )
        metrics["subtitle_codec"] = (
            str(subtitle.get("codec_name") or "")
            if isinstance(subtitle, dict)
            else None
        )

    def _probe_loudness(self, path: Path) -> dict[str, float]:
        result = self.runner.run(
            (
                self.runner.ffmpeg_executable(),
                "-hide_banner",
                "-nostats",
                "-i",
                str(path),
                "-map",
                "0:a:0",
                "-filter:a",
                "ebur128=peak=true",
                "-f",
                "null",
                "-",
            )
        )
        if result.exit_code != 0:
            raise ValidationError(
                result.stderr.strip() or "FFmpeg loudness analysis failed"
            )
        integrated_values = re.findall(
            r"\bI:\s*(-?\d+(?:\.\d+)?)\s+LUFS",
            result.stderr,
        )
        peak_values = re.findall(
            r"\bPeak:\s*(-?\d+(?:\.\d+)?)\s+dBFS",
            result.stderr,
        )
        if not integrated_values or not peak_values:
            raise ValidationError("FFmpeg loudness metrics are missing")
        return {
            "integrated_lufs": float(integrated_values[-1]),
            "true_peak_dbfs": float(peak_values[-1]),
        }

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00",
            "Z",
        )


def _scene_intermediates_ready(paths: Sequence[Path], expected_count: int) -> bool:
    return len(paths) == expected_count and all(
        Path(path).is_file() and Path(path).stat().st_size > 0 for path in paths
    )


def _subtitle_ready(path: Path, revision: SubtitleRevision) -> bool:
    candidate = Path(path)
    return bool(
        candidate.is_file()
        and candidate.stat().st_size > 0
        and _sha256_file(candidate) == revision.content_sha256
    )


def _frame_rate(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if value > 0 else None
    if not isinstance(value, str) or not value.strip() or value == "0/0":
        return None
    try:
        result = float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None
    return result if result > 0 else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if result >= 0 else None


def _integer(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    return result if result > 0 else None


def _check_error(key: str) -> str:
    return {
        "valid_container": "output container is not a valid MP4/MOV",
        "h264_video": "output video codec is not H.264",
        "aac_audio": "output audio codec is not AAC",
        "expected_resolution": "output resolution does not match the render profile",
        "expected_aspect_ratio": "output aspect ratio does not match the render profile",
        "expected_frame_rate": "output frame rate does not match the render profile",
        "expected_duration": "output duration is outside the allowed sync bound",
        "audio_stream": "output audio stream is missing",
        "audio_sync": "audio and video durations are outside the sync bound",
        "scene_intermediates": "one or more rendered scene intermediates are missing",
        "subtitle_artifact": "subtitle artifact is missing or has the wrong checksum",
        "subtitle_track": "requested subtitle track is missing",
        "loudness": "integrated loudness is outside -18 to -14 LUFS",
        "true_peak": "true peak exceeds -1.0 dBFS",
        "file_exists": "rendered video is missing",
        "nonzero_size": "rendered video is empty",
        "checksum": "rendered video checksum failed",
    }.get(key, f"media validation check failed: {key}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
