"""Check rendered streams and intermediate media against expected properties."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.domain.rendering import (
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleRevision,
    SubtitleSegment,
    VisualAllocation,
)
from core.production.video import MediaValidator
from core.production.video.ffmpeg_runner import CommandResult
from exceptions.validation import ValidationError


SHA = hashlib.sha256(b"fixture").hexdigest()
NOW = datetime(2026, 7, 31, tzinfo=timezone.utc)


class _ProbeRunner:
    def __init__(self, payload: dict | None = None, *, corrupt: bool = False) -> None:
        self.payload = payload or _probe_payload()
        self.corrupt = corrupt

    def probe_version(self) -> str:
        return "ffprobe version test-7.1"

    def probe(self, path: Path):
        assert path.is_file()
        if self.corrupt:
            raise ValidationError("invalid data found when processing input")
        return self.payload


class _LoudnessRunner:
    def ffmpeg_executable(self) -> str:
        return "ffmpeg"

    def run(self, arguments):
        command = tuple(arguments)
        return CommandResult(
            command,
            0,
            "",
            "Summary:\n  Integrated loudness:\n    I: -15.8 LUFS\n"
            "  True peak:\n    Peak: -1.3 dBFS\n",
        )


def _probe_payload(
    *,
    video_codec: str = "h264",
    audio_codec: str = "aac",
    width: int = 1920,
    height: int = 1080,
    duration: float = 4.0,
    audio_duration: float = 4.0,
    subtitle: bool = True,
) -> dict:
    streams = [
        {
            "codec_type": "video",
            "codec_name": video_codec,
            "width": width,
            "height": height,
            "avg_frame_rate": "30000/1000",
            "duration": str(duration),
        },
        {
            "codec_type": "audio",
            "codec_name": audio_codec,
            "duration": str(audio_duration),
        },
    ]
    if subtitle:
        streams.append({"codec_type": "subtitle", "codec_name": "mov_text"})
    return {
        "format": {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration": str(duration),
        },
        "streams": streams,
    }


def _fixtures(tmp_path: Path):
    output = tmp_path / "final.mp4"
    output.write_bytes(b"valid mp4 fixture")
    audio = tmp_path / "audio.wav"
    visual = tmp_path / "visual.png"
    audio.write_bytes(b"audio")
    visual.write_bytes(b"image")
    text = "Approved narration."
    segment = SubtitleSegment(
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
        subtitle_segments=(segment,),
        transition="none",
        transition_duration_sec=0.0,
    )
    plan = RenderPlan(
        topic="render_demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scene_plan",
        request=RenderRequest(topic="render_demo", embed_subtitle_track=True),
        scenes=(scene,),
        total_duration_sec=4.0,
        created_at=NOW.isoformat(),
    )
    subtitle = tmp_path / "final.srt"
    subtitle.write_text(
        "1\n00:00:00,000 --> 00:00:04,000\nApproved narration.\n",
        encoding="utf-8",
    )
    subtitle_revision = SubtitleRevision(
        subtitle_revision_id="subtitle_revision",
        topic="render_demo",
        final_script_revision_id="rev_final",
        scene_script_revision_ids={"scene_one": "rev_script"},
        segments=(segment,),
        subtitle_format="srt",
        source_path="final.srt",
        content_sha256=hashlib.sha256(subtitle.read_bytes()).hexdigest(),
        duration_sec=4.0,
        created_at=NOW.isoformat(),
    )
    scene_path = tmp_path / "scene_one.mp4"
    scene_path.write_bytes(b"scene")
    return output, plan, subtitle_revision, subtitle, [scene_path]


def _validate(tmp_path: Path, runner: _ProbeRunner):
    output, plan, subtitle_revision, subtitle, scenes = _fixtures(tmp_path)
    return MediaValidator(
        runner,
        loudness_probe=lambda path: {
            "integrated_lufs": -16.1,
            "true_peak_dbfs": -1.4,
        },
        clock=lambda: NOW,
    ).validate(
        video_revision_id="video_revision",
        output_path=output,
        plan=plan,
        subtitle_revision=subtitle_revision,
        subtitle_path=subtitle,
        scene_paths=scenes,
    )


def test_valid_mp4_passes_codec_sync_subtitle_and_loudness_checks(tmp_path: Path) -> None:
    report = _validate(tmp_path, _ProbeRunner())

    assert report.status == "passed"
    assert report.valid is True
    assert all(report.checks.values())
    assert report.metrics["video_codec"] == "h264"
    assert report.metrics["audio_codec"] == "aac"
    assert report.metrics["integrated_lufs"] == -16.1
    assert report.ffprobe_version == "ffprobe version test-7.1"


def test_wrong_codecs_resolution_and_audio_sync_fail(tmp_path: Path) -> None:
    report = _validate(
        tmp_path,
        _ProbeRunner(
            _probe_payload(
                video_codec="vp9",
                audio_codec="opus",
                width=1280,
                height=720,
                audio_duration=2.5,
            )
        ),
    )

    assert report.valid is False
    assert report.checks["h264_video"] is False
    assert report.checks["aac_audio"] is False
    assert report.checks["expected_resolution"] is False
    assert report.checks["audio_sync"] is False


def test_corrupted_mp4_returns_failed_validation_report(tmp_path: Path) -> None:
    report = _validate(tmp_path, _ProbeRunner(corrupt=True))

    assert report.status == "failed"
    assert any("media probe failed" in error for error in report.errors)
    assert report.checks["valid_container"] is False


def test_missing_video_is_rejected_before_probe(tmp_path: Path) -> None:
    output, plan, subtitle_revision, subtitle, scenes = _fixtures(tmp_path)
    output.unlink()
    validator = MediaValidator(
        _ProbeRunner(),
        loudness_probe=lambda path: {},
    )

    with pytest.raises(ValidationError, match="video is missing"):
        validator.validate(
            video_revision_id="video_revision",
            output_path=output,
            plan=plan,
            subtitle_revision=subtitle_revision,
            subtitle_path=subtitle,
            scene_paths=scenes,
        )


def test_missing_scene_and_subtitle_are_explicit_failures(tmp_path: Path) -> None:
    output, plan, subtitle_revision, subtitle, scenes = _fixtures(tmp_path)
    scenes[0].unlink()
    subtitle.write_text("changed", encoding="utf-8")
    report = MediaValidator(
        _ProbeRunner(),
        loudness_probe=lambda path: {
            "integrated_lufs": -16.0,
            "true_peak_dbfs": -1.5,
        },
    ).validate(
        video_revision_id="video_revision",
        output_path=output,
        plan=plan,
        subtitle_revision=subtitle_revision,
        subtitle_path=subtitle,
        scene_paths=scenes,
    )

    assert report.checks["scene_intermediates"] is False
    assert report.checks["subtitle_artifact"] is False
    assert report.valid is False


def test_default_loudness_probe_parses_ebur128_summary(tmp_path: Path) -> None:
    video = tmp_path / "final.mp4"
    video.write_bytes(b"video")

    metrics = MediaValidator(_LoudnessRunner())._probe_loudness(video)

    assert metrics == {
        "integrated_lufs": -15.8,
        "true_peak_dbfs": -1.3,
    }
