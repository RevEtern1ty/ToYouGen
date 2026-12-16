"""Render and inspect real video with FFmpeg and ffprobe."""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import struct
import wave
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.domain.rendering import (
    RenderPlan,
    RenderProfile,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from core.production.video import FFmpegRunner, MediaToolResolver, RenderEngine


_MEDIA_TOOLS = MediaToolResolver().resolve()
FFMPEG_PATH = (
    os.environ.get("TOYOUGEN_FFMPEG_PATH")
    or _MEDIA_TOOLS.ffmpeg_path
    or shutil.which("ffmpeg")
)
FFPROBE_PATH = (
    os.environ.get("TOYOUGEN_FFPROBE_PATH")
    or _MEDIA_TOOLS.ffprobe_path
    or shutil.which("ffprobe")
)
FFMPEG_AVAILABLE = bool(FFMPEG_PATH and FFPROBE_PATH)


@pytest.mark.skipif(
    not FFMPEG_AVAILABLE,
    reason="FFmpeg and ffprobe are unavailable; real media integration is skipped",
)
def test_real_ffmpeg_renders_one_scene_h264_aac_video(tmp_path: Path) -> None:
    visual = tmp_path / "visual.ppm"
    visual.write_text(
        "P3\n2 2\n255\n35 49 72  77 126 168\n"
        "77 126 168  35 49 72\n",
        encoding="ascii",
    )
    audio = tmp_path / "narration.wav"
    _write_tone(audio, duration_sec=1.0)
    text = "Approved integration narration."
    segment = SubtitleSegment(
        sequence=1,
        scene_id="scene_real",
        start_sec=0.0,
        end_sec=1.0,
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        timing_source="scene_duration",
    )
    profile = RenderProfile(
        width=320,
        height=180,
        fps=12.0,
        preset="ultrafast",
        crf=28,
    )
    plan = RenderPlan(
        topic="real_ffmpeg",
        final_script_revision_id="revision_final",
        scene_plan_revision_id="revision_scene_plan",
        request=RenderRequest(
            topic="real_ffmpeg",
            profile=profile,
            embed_subtitle_track=False,
        ),
        scenes=(
            SceneRenderPlan(
                scene_id="scene_real",
                scene_revision_id="revision_scene",
                scene_script_revision_id="revision_scene_script",
                audio_revision_id="revision_audio",
                audio_sha256=_sha256(audio),
                audio_path=str(audio),
                start_sec=0.0,
                end_sec=1.0,
                target_duration_sec=1.0,
                visual_allocations=(
                    VisualAllocation(
                        slot_kind="primary",
                        media_type="image",
                        asset_revision_id="revision_visual",
                        content_sha256=_sha256(visual),
                        source_path=str(visual),
                        start_sec=0.0,
                        end_sec=1.0,
                        duration_sec=1.0,
                        effect="static",
                    ),
                ),
                subtitle_segments=(segment,),
                transition="none",
                transition_duration_sec=0.0,
            ),
        ),
        total_duration_sec=1.0,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    runner = _runner()

    result = RenderEngine(runner).render(plan, tmp_path / "render")
    probe = runner.probe(result.output_path)
    streams = probe["streams"]
    video_stream = next(item for item in streams if item["codec_type"] == "video")
    audio_stream = next(item for item in streams if item["codec_type"] == "audio")

    assert result.output_path.stat().st_size > 0
    assert video_stream["codec_name"] == "h264"
    assert (video_stream["width"], video_stream["height"]) == (320, 180)
    assert audio_stream["codec_name"] == "aac"
    assert abs(float(probe["format"]["duration"]) - 1.0) < 0.15


@pytest.mark.skipif(
    not FFMPEG_AVAILABLE,
    reason="FFmpeg and ffprobe are unavailable; real media integration is skipped",
)
def test_real_crossfade_keeps_audio_and_video_in_sync(tmp_path: Path) -> None:
    profile = RenderProfile(
        width=320,
        height=180,
        fps=12.0,
        preset="ultrafast",
        crf=28,
    )
    first = _real_scene(tmp_path, sequence=1, start_sec=0.0)
    second = _real_scene(
        tmp_path,
        sequence=2,
        start_sec=0.85,
        transition="crossfade",
    )
    plan = RenderPlan(
        topic="real_crossfade",
        final_script_revision_id="revision_final",
        scene_plan_revision_id="revision_scene_plan",
        request=RenderRequest(
            topic="real_crossfade",
            profile=profile,
            transition="crossfade",
            transition_duration_sec=0.35,
            embed_subtitle_track=False,
        ),
        scenes=(first, second),
        total_duration_sec=2.05,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    runner = _runner()

    result = RenderEngine(runner).render(plan, tmp_path / "render")
    probe = runner.probe(result.output_path)
    streams = probe["streams"]
    video = next(item for item in streams if item["codec_type"] == "video")
    audio = next(item for item in streams if item["codec_type"] == "audio")

    assert abs(float(probe["format"]["duration"]) - plan.total_duration_sec) <= 0.25
    assert abs(float(video["duration"]) - float(audio["duration"])) <= 0.25


def _runner() -> FFmpegRunner:
    return FFmpegRunner(
        ffmpeg_path=str(FFMPEG_PATH),
        ffprobe_path=str(FFPROBE_PATH),
        timeout_sec=60,
    )


def _real_scene(
    tmp_path: Path,
    *,
    sequence: int,
    start_sec: float,
    transition: str = "none",
) -> SceneRenderPlan:
    duration = 1.2
    scene_id = f"scene_{sequence:03d}"
    visual = tmp_path / f"visual_{sequence}.ppm"
    visual.write_text(
        "P3\n2 2\n255\n35 49 72  77 126 168\n"
        "77 126 168  35 49 72\n",
        encoding="ascii",
    )
    audio = tmp_path / f"narration_{sequence}.wav"
    _write_tone(audio, duration_sec=duration)
    text = f"Approved crossfade narration {sequence}."
    end_sec = start_sec + duration
    subtitle = SubtitleSegment(
        sequence=sequence,
        scene_id=scene_id,
        start_sec=start_sec,
        end_sec=end_sec,
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        timing_source="scene_duration",
    )
    return SceneRenderPlan(
        scene_id=scene_id,
        scene_revision_id=f"revision_scene_{sequence}",
        scene_script_revision_id=f"revision_scene_script_{sequence}",
        audio_revision_id=f"revision_audio_{sequence}",
        audio_sha256=_sha256(audio),
        audio_path=str(audio),
        start_sec=start_sec,
        end_sec=end_sec,
        target_duration_sec=duration,
        visual_allocations=(
            VisualAllocation(
                slot_kind="primary",
                media_type="image",
                asset_revision_id=f"revision_visual_{sequence}",
                content_sha256=_sha256(visual),
                source_path=str(visual),
                start_sec=start_sec,
                end_sec=end_sec,
                duration_sec=duration,
                effect="static",
            ),
        ),
        subtitle_segments=(subtitle,),
        transition=transition,
        transition_duration_sec=0.35 if transition == "crossfade" else 0.0,
    )


def _write_tone(path: Path, *, duration_sec: float) -> None:
    sample_rate = 48_000
    frame_count = int(sample_rate * duration_sec)
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        for index in range(frame_count):
            sample = int(9000 * math.sin(2 * math.pi * 440 * index / sample_rate))
            stream.writeframesraw(struct.pack("<h", sample))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
