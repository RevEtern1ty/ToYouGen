"""Verify subtitle timing and inclusion in rendered media."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from core.application.rendering import SubtitleService
from core.domain.rendering import (
    RenderPlan,
    RenderRequest,
    SceneRenderPlan,
    SubtitleSegment,
    VisualAllocation,
)
from exceptions.validation import ValidationError


SHA = hashlib.sha256(b"fixture").hexdigest()
NOW = datetime(2026, 7, 31, tzinfo=timezone.utc)


def _plan(tmp_path: Path, *, crossfade: bool = False) -> RenderPlan:
    scene_one = _scene(
        tmp_path,
        "scene_one",
        1,
        0.0,
        4.0,
        timing_source="provider_alignment",
    )
    start_two = 3.65 if crossfade else 4.0
    scene_two = _scene(
        tmp_path,
        "scene_two",
        2,
        start_two,
        start_two + 5.0,
        transition="crossfade" if crossfade else "none",
        transition_duration=0.35 if crossfade else 0.0,
    )
    return RenderPlan(
        topic="render_demo",
        final_script_revision_id="rev_final",
        scene_plan_revision_id="rev_scene_plan",
        request=RenderRequest(
            topic="render_demo",
            transition="crossfade" if crossfade else "none",
        ),
        scenes=(scene_one, scene_two),
        total_duration_sec=scene_two.end_sec,
        created_at=NOW.isoformat(),
    )


def _scene(
    tmp_path: Path,
    scene_id: str,
    sequence: int,
    start: float,
    end: float,
    *,
    timing_source: str = "scene_duration",
    transition: str = "none",
    transition_duration: float = 0.0,
) -> SceneRenderPlan:
    text = f"Approved subtitle text for {scene_id}."
    audio = tmp_path / f"{scene_id}.wav"
    image = tmp_path / f"{scene_id}.png"
    audio.write_bytes(b"audio")
    image.write_bytes(b"image")
    return SceneRenderPlan(
        scene_id=scene_id,
        scene_revision_id=f"rev_{scene_id}",
        scene_script_revision_id=f"rev_script_{scene_id}",
        audio_revision_id=f"audio_{scene_id}",
        audio_sha256=SHA,
        audio_path=str(audio),
        start_sec=start,
        end_sec=end,
        target_duration_sec=end - start,
        visual_allocations=(
            VisualAllocation(
                slot_kind="primary",
                media_type="image",
                asset_revision_id=f"visual_{scene_id}",
                content_sha256=SHA,
                source_path=str(image),
                start_sec=start,
                end_sec=end,
                duration_sec=end - start,
                effect="static",
            ),
        ),
        subtitle_segments=(
            SubtitleSegment(
                sequence=sequence,
                scene_id=scene_id,
                start_sec=start,
                end_sec=end,
                text=text,
                text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                timing_source=timing_source,
            ),
        ),
        transition=transition,
        transition_duration_sec=transition_duration,
    )


def test_srt_is_revision_bound_and_uses_millisecond_timing(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    revision = SubtitleService(clock=lambda: NOW).generate(plan, tmp_path / "render")
    path = tmp_path / "render" / revision.source_path
    content = path.read_text(encoding="utf-8")

    assert revision.final_script_revision_id == "rev_final"
    assert revision.scene_script_revision_ids == {
        "scene_one": "rev_script_scene_one",
        "scene_two": "rev_script_scene_two",
    }
    assert "00:00:00,000 --> 00:00:04,000" in content
    assert "00:00:04,000 --> 00:00:09,000" in content
    assert "Approved subtitle text for scene_two." in content
    assert hashlib.sha256(path.read_bytes()).hexdigest() == revision.content_sha256
    assert (path.parent / "revision.json").is_file()


def test_multiline_narration_becomes_valid_readable_srt_cues(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    text = (
        "The first paragraph contains enough approved narration to require a readable "
        "subtitle break instead of one oversized cue.\n\n"
        "The second paragraph must remain complete without creating an invalid blank "
        "line inside an SRT cue."
    )
    source = replace(
        plan.scenes[0].subtitle_segments[0],
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
    first_scene = replace(plan.scenes[0], subtitle_segments=(source,))
    plan = replace(plan, scenes=(first_scene, plan.scenes[1]))

    revision = SubtitleService(clock=lambda: NOW).generate(plan, tmp_path / "render")
    content = (tmp_path / "render" / revision.source_path).read_text(encoding="utf-8")
    blocks = content.strip().split("\n\n")
    expected = " ".join(
        segment.text
        for scene in plan.scenes
        for segment in scene.subtitle_segments
    )
    actual = " ".join(segment.text for segment in revision.segments)

    assert len(blocks) == len(revision.segments) > len(plan.scenes)
    assert all(len(block.splitlines()) == 3 for block in blocks)
    assert all(" --> " in block for block in blocks)
    assert " ".join(expected.split()) == " ".join(actual.split())
    assert max(len(segment.text) for segment in revision.segments) <= 92


def test_crossfade_overlap_is_allowed_only_within_transition(tmp_path: Path) -> None:
    plan = _plan(tmp_path, crossfade=True)
    SubtitleService.validate(
        plan,
        tuple(segment for scene in plan.scenes for segment in scene.subtitle_segments),
    )
    second = plan.scenes[1]
    bad_segment = replace(
        second.subtitle_segments[0],
        start_sec=3.0,
        text_sha256=second.subtitle_segments[0].text_sha256,
    )
    bad_scene = replace(
        second,
        start_sec=3.0,
        target_duration_sec=second.end_sec - 3.0,
        subtitle_segments=(bad_segment,),
    )
    bad_plan = replace(plan, scenes=(plan.scenes[0], bad_scene))

    with pytest.raises(ValidationError, match="overlap exceeds transition"):
        SubtitleService.validate(
            bad_plan,
            (plan.scenes[0].subtitle_segments[0], bad_segment),
        )


def test_subtitle_checksum_must_match_approved_text(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    segment = plan.scenes[0].subtitle_segments[0]
    corrupted = replace(segment, text_sha256="0" * 64)

    with pytest.raises(ValidationError, match="checksum"):
        SubtitleService.validate(plan, (corrupted, plan.scenes[1].subtitle_segments[0]))
