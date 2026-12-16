"""Derive timed subtitle cues and write subtitle tracks."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from core.domain.rendering import RenderPlan, SubtitleRevision, SubtitleSegment
from core.infrastructure.storage.atomic import atomic_publish_files
from exceptions.validation import ValidationError


class SubtitleService:
    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def generate(self, plan: RenderPlan, render_root: Path) -> SubtitleRevision:
        source_segments = tuple(
            segment
            for scene in plan.scenes
            for segment in scene.subtitle_segments
        )
        self.validate(plan, source_segments)
        segments = _expand_segments(source_segments)
        self.validate(plan, segments)
        content = segments_to_srt(segments)
        payload = content.encode("utf-8")
        content_sha256 = hashlib.sha256(payload).hexdigest()
        revision_id = f"subtitle_{content_sha256[:20]}"
        root = Path(render_root).resolve()
        relative = Path("subtitles") / revision_id / "final.srt"
        path = (root / relative).resolve()
        if root != path and root not in path.parents:
            raise ValidationError("subtitle path escapes render root")
        revision = SubtitleRevision(
            subtitle_revision_id=revision_id,
            topic=plan.topic,
            final_script_revision_id=plan.final_script_revision_id,
            scene_script_revision_ids={
                scene.scene_id: scene.scene_script_revision_id
                for scene in plan.scenes
            },
            segments=segments,
            subtitle_format="srt",
            source_path=relative.as_posix(),
            content_sha256=content_sha256,
            duration_sec=plan.total_duration_sec,
            created_at=self._timestamp(),
        )
        metadata_path = path.parent / "revision.json"
        metadata = json.dumps(
            revision.to_dict(),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ) + "\n"
        atomic_publish_files(
            {
                path: lambda target: target.write_bytes(payload),
                metadata_path: lambda target: target.write_text(
                    metadata,
                    encoding="utf-8",
                ),
            }
        )
        return revision

    @staticmethod
    def validate(
        plan: RenderPlan,
        segments: tuple[SubtitleSegment, ...],
    ) -> None:
        if not segments:
            raise ValidationError("subtitle segments are missing")
        expected_sequence = list(range(1, len(segments) + 1))
        if [segment.sequence for segment in segments] != expected_sequence:
            raise ValidationError("subtitle sequence must be contiguous")
        scenes = {scene.scene_id: scene for scene in plan.scenes}
        scene_order = {scene.scene_id: index for index, scene in enumerate(plan.scenes)}
        previous: SubtitleSegment | None = None
        previous_order = -1
        for segment in segments:
            scene = scenes.get(segment.scene_id)
            if scene is None:
                raise ValidationError(
                    f"subtitle references inactive scene: {segment.scene_id}"
                )
            if scene_order[segment.scene_id] < previous_order:
                raise ValidationError("subtitle scene timing is not monotonic")
            previous_order = scene_order[segment.scene_id]
            if not scene.start_sec <= segment.start_sec < segment.end_sec <= scene.end_sec:
                raise ValidationError(
                    f"subtitle timing escapes scene bounds: {segment.scene_id}"
                )
            if hashlib.sha256(segment.text.encode("utf-8")).hexdigest() != segment.text_sha256:
                raise ValidationError("subtitle text checksum does not match")
            if previous is not None and segment.start_sec < previous.end_sec:
                overlap = previous.end_sec - segment.start_sec
                allowed = scene.transition_duration_sec + 0.01
                if scene.transition != "crossfade" or overlap > allowed:
                    raise ValidationError("subtitle timing overlap exceeds transition")
            previous = segment

    def _timestamp(self) -> str:
        return self._clock().astimezone(timezone.utc).isoformat().replace(
            "+00:00",
            "Z",
        )


def segments_to_srt(segments: tuple[SubtitleSegment, ...]) -> str:
    blocks: list[str] = []
    for segment in segments:
        text = " ".join(segment.text.split())
        blocks.append(
            f"{segment.sequence}\n"
            f"{srt_time(segment.start_sec)} --> {srt_time(segment.end_sec)}\n"
            f"{text}\n"
        )
    return "\n".join(blocks)


def _expand_segments(
    segments: tuple[SubtitleSegment, ...],
) -> tuple[SubtitleSegment, ...]:
    expanded: list[SubtitleSegment] = []
    sequence = 1
    for segment in segments:
        chunks = _cue_chunks(segment.text)
        weights = [max(1, len(chunk.replace(" ", ""))) for chunk in chunks]
        total_weight = sum(weights)
        elapsed_weight = 0
        duration = segment.end_sec - segment.start_sec
        for index, (chunk, weight) in enumerate(zip(chunks, weights, strict=True)):
            start = segment.start_sec + duration * elapsed_weight / total_weight
            elapsed_weight += weight
            end = (
                segment.end_sec
                if index == len(chunks) - 1
                else segment.start_sec + duration * elapsed_weight / total_weight
            )
            expanded.append(
                SubtitleSegment(
                    sequence=sequence,
                    scene_id=segment.scene_id,
                    start_sec=start,
                    end_sec=end,
                    text=chunk,
                    text_sha256=hashlib.sha256(chunk.encode("utf-8")).hexdigest(),
                    timing_source=segment.timing_source,
                )
            )
            sequence += 1
    return tuple(expanded)


def _cue_chunks(text: str, *, preferred_chars: int = 72, max_chars: int = 92) -> tuple[str, ...]:
    words = " ".join(text.split()).split(" ")
    chunks: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join((*current, word))
        if current and len(candidate) > max_chars:
            chunks.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
        if len(" ".join(current)) >= preferred_chars and current[-1].endswith(
            (".", "!", "?", "\u2026", ":", ";")
        ):
            chunks.append(" ".join(current))
            current = []
    if current:
        chunks.append(" ".join(current))
    return tuple(chunks)


def srt_time(seconds: float) -> str:
    total_ms = max(0, round(float(seconds) * 1000.0))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, milliseconds = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"
