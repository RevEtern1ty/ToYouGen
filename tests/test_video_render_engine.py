"""Exercise render execution, cancellation and failed media commands."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.domain.rendering import (
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from core.production.video import (
    CommandResult,
    RenderCancelledError,
    RenderEngine,
    RenderExecutionError,
)


SHA = hashlib.sha256(b"fixture").hexdigest()
NOW = datetime(2026, 7, 31, tzinfo=timezone.utc).isoformat()


class _Runner:
    ffmpeg_path = "C:/Tools/FFmpeg Bin/ffmpeg.exe"

    def __init__(self, *, fail_at: int | None = None) -> None:
        self.commands: list[tuple[str, ...]] = []
        self.fail_at = fail_at

    def version(self) -> str:
        return "ffmpeg version test-7.1"

    def ffmpeg_executable(self) -> str:
        return self.ffmpeg_path

    def run(self, arguments, *, cwd=None):
        del cwd
        command = tuple(arguments)
        self.commands.append(command)
        if self.fail_at == len(self.commands):
            return CommandResult(command, 9, "", "fixture encoder failed")
        target = Path(command[-1])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"rendered-media-" + str(len(self.commands)).encode("ascii"))
        return CommandResult(command, 0, "fixture stdout", "")


def _plan(
    tmp_path: Path,
    *,
    scene_count: int = 1,
    effect: str = "static",
    music: Path | None = None,
    transition: str = "none",
) -> RenderPlan:
    scenes = []
    cursor = 0.0
    for index in range(1, scene_count + 1):
        scene_id = f"scene_{index:03d}"
        visual = tmp_path / f"visual {index} & safe.png"
        audio = tmp_path / f"audio {index}.wav"
        visual.write_bytes(b"image")
        audio.write_bytes(b"audio")
        duration = 2.5 + index
        transition_duration = 0.35 if index > 1 and transition == "crossfade" else 0.0
        cursor -= transition_duration
        end = cursor + duration
        subtitle = SubtitleSegment(
            sequence=index,
            scene_id=scene_id,
            start_sec=cursor,
            end_sec=end,
            text=f"Approved narration {index}.",
            text_sha256=hashlib.sha256(
                f"Approved narration {index}.".encode("utf-8")
            ).hexdigest(),
            timing_source="scene_duration",
        )
        scenes.append(
            SceneRenderPlan(
                scene_id=scene_id,
                scene_revision_id=f"rev_scene_{index}",
                scene_script_revision_id=f"rev_script_{index}",
                audio_revision_id=f"audio_revision_{index}",
                audio_sha256=SHA,
                audio_path=str(audio),
                start_sec=cursor,
                end_sec=end,
                target_duration_sec=duration,
                visual_allocations=(
                    VisualAllocation(
                        slot_kind="primary",
                        media_type="image",
                        asset_revision_id=f"visual_revision_{index}",
                        content_sha256=SHA,
                        source_path=str(visual),
                        start_sec=cursor,
                        end_sec=end,
                        duration_sec=duration,
                        effect=effect,
                    ),
                ),
                subtitle_segments=(subtitle,),
                transition=("none" if index == 1 else transition),
                transition_duration_sec=transition_duration,
            )
        )
        cursor = end
    return RenderPlan(
        topic="render_demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scene_plan",
        request=RenderRequest(
            topic="render_demo",
            motion_preset=effect,
            background_music_path=str(music) if music else None,
        ),
        scenes=tuple(scenes),
        total_duration_sec=cursor,
        created_at=NOW,
    )


def test_one_scene_render_uses_argument_arrays_and_safe_paths(tmp_path: Path) -> None:
    runner = _Runner()
    plan = _plan(tmp_path, effect="slow_zoom")
    result = RenderEngine(runner).render(plan, tmp_path / "job")

    assert result.output_path.read_bytes().startswith(b"rendered-media")
    assert result.exit_code == 0
    assert len(result.commands) == 3
    visual_command = result.commands[0]
    assert visual_command[0] == runner.ffmpeg_path
    assert str(tmp_path / "visual 1 & safe.png") in visual_command
    assert "-vf" in visual_command
    visual_filter = visual_command[visual_command.index("-vf") + 1]
    assert "zoompan" in visual_filter
    assert "zoom+0.0007619" in visual_filter
    assert ":d=105:" in visual_filter
    assert all(isinstance(command, tuple) for command in result.commands)


def test_multi_scene_render_records_duration_and_scene_intermediates(tmp_path: Path) -> None:
    runner = _Runner()
    plan = _plan(tmp_path, scene_count=2, effect="slow_pan")
    result = RenderEngine(runner).render(plan, tmp_path / "job")

    assert len(result.commands) == 5
    assert set(result.stage_timings_sec) == {
        "scene:scene_001",
        "scene:scene_002",
        "final_assembly",
    }
    first_visual = result.commands[0]
    assert first_visual[first_visual.index("-t") + 1] == "3.5"
    visual_filter = first_visual[first_visual.index("-vf") + 1]
    assert "zoompan" in visual_filter
    assert ":d=105:" in visual_filter
    assert (tmp_path / "job" / "scenes" / "scene_002.mp4").is_file()


def test_background_music_is_looped_ducked_and_limited(tmp_path: Path) -> None:
    music = tmp_path / "licensed music.wav"
    music.write_bytes(b"music")
    plan = _plan(tmp_path, music=music)
    result = RenderEngine(_Runner()).render(plan, tmp_path / "job")
    final = result.commands[-1]

    assert "-stream_loop" in final
    filter_value = final[final.index("-filter_complex") + 1]
    assert "volume=" in filter_value
    assert "amix=" in filter_value
    assert "loudnorm=" in filter_value
    assert "alimiter=" in filter_value


def test_crossfade_uses_deterministic_video_and_audio_filters(tmp_path: Path) -> None:
    plan = _plan(tmp_path, scene_count=2, transition="crossfade")
    result = RenderEngine(_Runner()).render(plan, tmp_path / "job")
    final = result.commands[-1]
    filter_value = final[final.index("-filter_complex") + 1]

    assert "xfade=transition=fade:duration=0.35:offset=3.15" in filter_value
    assert "acrossfade=d=0.35:c1=tri:c2=tri" in filter_value
    assert "tpad=stop_mode=clone:stop_duration=7.65" in filter_value
    assert "trim=duration=7.65,setpts=PTS-STARTPTS[vout]" in filter_value
    assert "apad=whole_dur=7.65" in filter_value
    assert "atrim=duration=7.65,asetpts=PTS-STARTPTS[atrim]" in filter_value
    assert final[final.index("-t") + 1] == "7.65"


def test_subtitle_track_and_burn_in_are_explicit_ffmpeg_stages(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    plan = RenderPlan(
        topic=plan.topic,
        final_script_revision_id=plan.final_script_revision_id,
        scene_plan_revision_id=plan.scene_plan_revision_id,
        request=RenderRequest(
            topic=plan.topic,
            burn_subtitles=True,
            embed_subtitle_track=True,
        ),
        scenes=plan.scenes,
        total_duration_sec=plan.total_duration_sec,
        created_at=plan.created_at,
    )
    subtitle = tmp_path / "subtitle with spaces.srt"
    subtitle.write_text("1\n00:00:00,000 --> 00:00:01,000\nText\n", encoding="utf-8")
    result = RenderEngine(_Runner()).render(
        plan,
        tmp_path / "job",
        subtitle_path=subtitle,
    )
    command = result.commands[-1]

    assert command[-1].endswith("final_video.mp4")
    assert command[command.index("-c:s") + 1] == "mov_text"
    assert "subtitles=filename=" in command[command.index("-vf") + 1]
    assert "subtitle_mux" in result.stage_timings_sec


def test_ffmpeg_failure_keeps_actionable_diagnostics(tmp_path: Path) -> None:
    runner = _Runner(fail_at=2)
    with pytest.raises(RenderExecutionError, match="fixture encoder failed") as exc:
        RenderEngine(runner).render(_plan(tmp_path), tmp_path / "job")

    assert exc.value.exit_code == 9
    assert exc.value.command == runner.commands[-1]
    assert (tmp_path / "job" / "segments").is_dir()


def test_cancellation_stops_between_stages(tmp_path: Path) -> None:
    runner = _Runner()
    calls = 0

    def cancel() -> bool:
        nonlocal calls
        calls += 1
        return calls >= 2

    with pytest.raises(RenderCancelledError, match="cancelled"):
        RenderEngine(runner).render(
            _plan(tmp_path, scene_count=2),
            tmp_path / "job",
            cancel_requested=cancel,
        )

    assert runner.commands == []


def test_resume_reuses_checksum_verified_scene(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    root = tmp_path / "job"
    first_runner = _Runner()
    RenderEngine(first_runner).render(plan, root)
    second_runner = _Runner()
    resumed = RenderEngine(second_runner).render(plan, root, resume=True)

    assert resumed.resumed_scene_ids == ("scene_001",)
    assert len(second_runner.commands) == 1
    assert second_runner.commands[0][-1].endswith("final_video.mp4")


def test_invalid_audio_is_rejected_before_ffmpeg_scene_stage(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    Path(plan.scenes[0].audio_path).write_bytes(b"")
    runner = _Runner()

    with pytest.raises(Exception, match="audio file is missing or empty"):
        RenderEngine(runner).render(plan, tmp_path / "job")

    assert len(runner.commands) == 1
