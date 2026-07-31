from __future__ import annotations

import hashlib
import math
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
from core.production.video import FFmpegRunner, RenderEngine


FFMPEG_AVAILABLE = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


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
    runner = FFmpegRunner(timeout_sec=60)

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
